"""Defacing before a volume leaves the clinic, and the guard of the folder that leaves (R-ANON-02, R-ANON-03,
R-ANON-04; phase 2, sections 5 and 7.3; OQ16).

**Method (A36: no tool or study for CBCT exists, so our own soft-tissue masking).**  Every voxel outside the
segmented structures - teeth, jaws, canals, sinuses, airway and the rest of the label map - takes the volume's
lowest value (air): the skin, the lips, the nose and the face's soft tissue go, the voxels of every segmented
structure stay as they were (V-07 asks for identical voxels in the region of the teeth and jaws).  No margin is kept
around the structures: a margin would be a number nobody has validated yet, and none is the most protective choice.
The label map must be ``predict``'s own segmentation of this very volume (its ``segmentation.json`` binds the two by
their digests): any other map - the volume itself, another study's map, an edited one - could keep the face.
Whether the face is really gone (72 surface renders, two raters) and whether the model segments the defaced volume
as before (Dice of teeth and jaws >= 0.999) is validation V-07, in the clinic: until it has passed, the method is a
candidate, no clinic volume leaves (OQ10 a), and the volumes it makes are personal data all the same (GDPR recital
26; generative models restore faces in part).

**The guard (``guard_share``).**  A folder may leave the clinic only when it is a real folder (not an archive, a
link or a missing path) with at least one volume, every volume and label map in it is the very file ``deface``
wrote (its file sha256 - so a rewritten header or a swapped volume is refused - and its voxel digest), every
sidecar has exactly the fields the anonymiser and the defacing write, the manifest exactly the anonymiser's columns
and only rows of volumes in the folder, and there is no link, no DICOM file, no identifier table of the clinic, no
folder of unchecked copies and no other file.  ``transfer_refusals`` adds the policy: nothing leaves while the
defacing method is not validated.  ``dentalct phi-audit`` runs both; every transfer starts with it.  A proxy that
refuses anything the guard has not passed is the next step of stage 5(a).
"""

from __future__ import annotations

import csv
import fnmatch
import json
import os
import re
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from . import labels as L
from . import provenance as PV
from . import volmeta

VALIDATION = "V-07 not done"         # becomes "V-07 passed: <record>" only with the validation and a code review
METHOD = ("segmentation mask: every voxel outside the segmented structures set to the volume's lowest value; "
          "no margin (candidate method, validation V-07 not done)")
PRIVATE_TABLES = ("ids.csv", "*_private.csv", "*mapping*.csv", "pairs.csv", "*_pairs.csv", "test_patients.txt")
PRIVATE_DIRS = ("ceph_pending",)
VOLUME_SUFFIXES = (".nii.gz", ".nii", ".nrrd", ".mha", ".mhd")
DICOM_SUFFIXES = (".dcm", ".dicom")
MANIFEST = "manifest_cbct.csv"
FIXED_NAMES = (MANIFEST, "ids.csv", "cbct_private.csv", "cbct_cases_private.csv", "ceph_pending")
INTEGER_PIXELS = (sitk.sitkUInt8, sitk.sitkInt8, sitk.sitkUInt16, sitk.sitkInt16, sitk.sitkUInt32, sitk.sitkInt32)
LABEL_VALUES = frozenset({0, *L.SCHEMA_V2_TF3.values, *L.DECIDUOUS_FDI, *(L.PULP_OFFSET + f for f in L.DECIDUOUS_FDI),
                          *L.UNNUMBERED_TEETH, L.CANAL_UNSIDED, L.NASOPALATINE_CANAL, L.MENTAL_FORAMEN})


class DefaceError(RuntimeError):
    """A refusal: the text names no file of the patient (only the study ID or the rule)."""


# ----------------------------------------------------------------------------------------------
# Defacing
# ----------------------------------------------------------------------------------------------

def check_label_map(labels: sitk.Image) -> None:
    """A segmentation and nothing else: integer voxels, every value a class of the label schema."""
    if labels.GetPixelID() not in INTEGER_PIXELS:
        raise DefaceError("the label map must have integer voxels (a segmentation, not a grey volume)")
    vals = {int(v) for v in np.unique(sitk.GetArrayViewFromImage(labels))}
    if not vals <= LABEL_VALUES:
        raise DefaceError(f"the label map holds {len(vals - LABEL_VALUES)} value(s) that are no class of the schema")


def deface(image: sitk.Image, labels: sitk.Image) -> tuple[sitk.Image, dict]:
    """The defaced volume and a report: what was kept (the segmented structures, voxel for voxel) and removed."""
    if image.GetSize() != labels.GetSize():
        raise DefaceError("the label map must lie on the volume's grid (segment this very volume first)")
    check_label_map(labels)
    arr = sitk.GetArrayFromImage(image)
    keep = sitk.GetArrayViewFromImage(labels) > 0
    if not keep.any():
        raise DefaceError("the label map is empty: nothing to keep, nothing to deface by")
    floor = arr.min()
    out = np.where(keep, arr, floor).astype(arr.dtype)
    img = sitk.GetImageFromArray(out)
    img.CopyInformation(image)
    report = {"method": METHOD, "kept_fraction": round(float(keep.mean()), 4),
              "changed_voxels": int(np.count_nonzero(out != arr)), "fill_value": "lowest value of the volume"}
    return img, report


def labels_on_grid(labels: sitk.Image, image: sitk.Image) -> sitk.Image:
    """The label map on the volume's grid (nearest neighbour, in patient space): predict segments a resampled copy,
    the defacing works on the anonymised volume itself."""
    if labels.GetSize() == image.GetSize() and np.allclose(labels.GetSpacing(), image.GetSpacing()) and \
            np.allclose(labels.GetOrigin(), image.GetOrigin()) and np.allclose(labels.GetDirection(),
                                                                                image.GetDirection()):
        return labels
    return sitk.Resample(labels, image, sitk.Transform(), sitk.sitkNearestNeighbor, 0, labels.GetPixelID())


def check_segmentation_of(volume: sitk.Image, labels: sitk.Image, seg_info: dict | None, study_id: str) -> None:
    """The label map is predict's own, unedited segmentation of this very volume (R-ANON-02: the map decides what is
    kept, so anything else could keep the face)."""
    if not seg_info:
        raise DefaceError("no segmentation.json of predict next to the label map: only predict's own segmentation "
                          "of this volume may decide what is kept")
    inputs = ((seg_info.get("provenance") or {}).get("inputs") or {})
    if seg_info.get("study_id") != study_id:
        raise DefaceError("the segmentation belongs to another study")
    if inputs.get("input_sha256") != PV.image_digest(volume):
        raise DefaceError("the segmentation was made of another volume (or the volume changed since)")
    if inputs.get("labels_sha256") != PV.image_digest(labels):
        raise DefaceError("the label map is not the one predict wrote (edited or swapped): deface by predict's map")


def known_device_strings(directory=None) -> set[str]:
    """The header strings of the device profiles (``configs/devices``), ``verify`` excluded: the only device text a
    share may carry (m-2: any other text could be anything; until OQ23 fills the profiles there is none)."""
    from .qa.orientation import load_profiles

    out = set()
    for prof in load_profiles(directory):
        for v in ((prof.get("match") or {}).values()):
            t = str(v or "").strip().lower()
            if t and t != "verify":
                out.add(t)
    return out


def _known(value, known: set[str]) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in known)


def defaced_sidecar(meta: dict | None, study_id: str, defaced: sitk.Image, labels: sitk.Image, report: dict,
                    seg_input_sha256: str) -> dict:
    """The sidecar of the defaced volume: the anonymiser's record with the defacing state (R-ANON-02); device
    strings that no device profile names are left out (null).  The file digests are added by ``seal`` once the
    files are written."""
    base = dict(meta or {"schema_version": volmeta.SCHEMA, "written_by": volmeta.written_by(), "study_id": study_id})
    if base.get("study_id") != study_id:
        raise DefaceError("the sidecar belongs to another study")
    known = known_device_strings()
    if isinstance(base.get("device"), dict):
        base["device"] = {k: (v if _known(v, known) else None) for k, v in base["device"].items()}
    base["deidentification"] = {**(base.get("deidentification") or {}), "defaced": True,
                                "recognizable_visual_features": "NO", "defacing": {
                                    "method": report["method"], "volume_sha256": PV.image_digest(defaced),
                                    "labels_sha256": PV.image_digest(labels), "labels_from": "predict",
                                    "segmentation_input_sha256": seg_input_sha256, "validation": VALIDATION}}
    return base


def seal(doc: dict, volume_file, labels_file) -> dict:
    """The sidecar with the sha256 of the written files: the guard refuses any other bytes."""
    d = dict(doc)
    deid = dict(d["deidentification"])
    deid["defacing"] = {**deid["defacing"], "volume_file_sha256": PV.file_digest(volume_file),
                        "labels_file_sha256": PV.file_digest(labels_file)}
    d["deidentification"] = deid
    return d


# ----------------------------------------------------------------------------------------------
# The guard of a folder before it leaves the clinic
# ----------------------------------------------------------------------------------------------

def _study_base(part: str) -> str:
    stem = part.split(".")[0]
    for suf in ("_labels",):
        stem = stem.removesuffix(suf)
    return stem


def _shown(rel: Path, k: int) -> str:
    """How a refusal names a file: as it is when every part of its path is a clinic study ID (a pseudonym with a
    letter) or a fixed name of the pipeline; otherwise by its number in the listing - a raw name may be a patient's
    or a card number (repo rule 4)."""
    from .ids import CLINIC

    def ok(part: str) -> bool:
        m = CLINIC.match(_study_base(part))
        return bool(m and re.search(r"[A-Z]", m.group(1))) or part in FIXED_NAMES
    return rel.as_posix() if all(ok(x) for x in rel.parts) else f"file {k} of the folder (its name is not a study ID)"


def _walk(folder: Path):
    """Every entry under ``folder``, links included and never followed."""
    for root, dirs, files in os.walk(folder, followlinks=False):
        for n in sorted(dirs) + sorted(files):
            yield Path(root) / n


def _is_volume(p: Path) -> bool:
    return p.name.lower().endswith(VOLUME_SUFFIXES)


def guard_share(folder) -> list[str]:
    """Problems that stop the folder from leaving the clinic (empty list = nothing in the folder stops it; the
    policy is ``transfer_refusals``).  Each line names a file by its study ID, else by its number."""
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return ["the path is not a folder (an archive, a link or a missing path): only a checked folder leaves"]
    problems, volumes, sidecars, manifest = [], {}, {}, None
    for k, p in enumerate(sorted(_walk(folder)), 1):
        relp = p.relative_to(folder)
        rel = _shown(relp, k)
        if p.is_symlink():
            problems.append(f"{rel}: a link - nothing that points elsewhere leaves")
            continue
        if any(part.lower() in PRIVATE_DIRS for part in relp.parts):
            problems.append(f"{rel}: a folder of copies not yet checked - never leaves the clinic")
            continue
        if p.is_dir():
            # a folder's name is free text too (m-1): a share holds deface's files at its top level only
            problems.append(f"{rel}: a folder - the share holds the defaced files at its top level only")
            continue
        if len(relp.parts) > 1:
            problems.append(f"{rel}: inside a folder - the share holds the defaced files at its top level only")
            continue
        name = p.name.lower()
        if any(fnmatch.fnmatch(name, pat) for pat in PRIVATE_TABLES):
            problems.append(f"{rel}: an identifier table of the clinic (R-ANON-04)")
        elif name.endswith(DICOM_SUFFIXES) or _looks_like_dicom(p):
            problems.append(f"{rel}: a DICOM file - only the defaced NIfTI volumes leave")
        elif _is_volume(p):
            problems += _volume_problems(p, rel)
            volumes[p.name] = p
        elif name.endswith(".json") and len(relp.parts) == 1 and not name.endswith(("_labels.json",)):
            sidecars[p.name] = (p, rel)
        elif p.name == MANIFEST and len(relp.parts) == 1:
            manifest = (p, rel)
        else:
            problems.append(f"{rel}: not a file the anonymiser or the defacing writes")
    for n, (p, rel) in sidecars.items():
        problems += _sidecar_problems(p, rel, volumes)
    if manifest is not None:
        problems += _manifest_problems(manifest[0], manifest[1], volumes)
    if not volumes:
        problems.append("no volume in the folder: nothing to check, nothing to send")
    return problems


def transfer_refusals(folder) -> list[str]:
    """The guard's problems and the policy: no clinic volume leaves while the defacing is not validated (V-07,
    OQ10 a), however clean the folder."""
    problems = guard_share(folder)
    # the release decides, not a field of the sidecar (m-2): VALIDATION changes with a reviewed code change once
    # V-07 has passed
    if not VALIDATION.startswith("V-07 passed"):
        problems.append("the defacing method is not validated (V-07): no clinic volume leaves yet (OQ10 a)")
    return problems


def _volume_problems(p: Path, rel: str) -> list[str]:
    from .ids import StudyIdError, study_id_from_path

    try:
        sid = study_id_from_path(p)
    except StudyIdError:
        return [f"{rel}: not named by a study ID (raw names never leave)"]
    try:
        meta = volmeta.read_sidecar(p)
    except volmeta.SidecarError as exc:
        return [f"{rel}: no sidecar of this study next to it that the anonymiser wrote ({exc})"]
    if meta is None or meta.get("study_id") != sid.study_id:
        return [f"{rel}: no sidecar of this study next to it"]
    d = meta.get("deidentification") or {}
    if d.get("defaced") is not True or d.get("recognizable_visual_features") != "NO":
        return [f"{rel}: not defaced (R-ANON-02): run dentalct deface first"]
    labels = p.name.lower().split(".")[0].endswith("_labels")
    f = d.get("defacing") or {}
    want_file = f.get("labels_file_sha256" if labels else "volume_file_sha256")
    want_vox = f.get("labels_sha256" if labels else "volume_sha256")
    if not want_file or PV.file_digest(p) != want_file:
        return [f"{rel}: not the file the defacing wrote (its bytes changed, or no digest is recorded)"]
    try:
        got = PV.image_digest(sitk.ReadImage(str(p)))
    except RuntimeError:
        return [f"{rel}: unreadable volume"]
    if not want_vox or got != want_vox:
        return [f"{rel}: the voxels differ from the defaced volume (or its label map) the sidecar names"]
    return []


# the fields the anonymiser (volmeta.sidecar) and the defacing write, and nothing else
_SIDE_KEYS = {"schema_version", "written_by", "study_id", "patient", "days_from_anchor", "device", "acquisition",
              "geometry", "deidentification"}
_PATIENT_KEYS = {"sex", "age", "age_source", "age_status"}
_DEFACING_KEYS = {"method", "volume_sha256", "labels_sha256", "labels_from", "segmentation_input_sha256",
                  "validation", "volume_file_sha256", "labels_file_sha256"}
_NUMBERISH = re.compile(r"^[0-9.eE+\- \\]{0,32}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError, UnicodeDecodeError):
        return None


def _sidecar_problems(p: Path, rel: str, volumes: dict) -> list[str]:
    from .ids import CLINIC

    doc = _read_json(p)
    stem = p.name[: -len(".json")]
    if isinstance(doc, dict) and doc.get("schema_version") in volmeta.OLD_SCHEMAS:
        return [f"{rel}: a sidecar of an earlier format ({doc['schema_version']}): dentalct migrate, then deface again"]
    if not isinstance(doc, dict) or doc.get("schema_version") != volmeta.SCHEMA:
        return [f"{rel}: not a file the anonymiser or the defacing writes"]
    bad = []
    if not CLINIC.match(stem) or doc.get("study_id") != stem:
        bad.append("its name and study ID")
    if f"{stem}.nii.gz" not in volumes:
        return [f"{rel}: a sidecar without its volume in the folder"]
    if not volmeta.marked(doc):
        # 0.2.0.dev8 / dev9 kept an adult's age of an earlier sidecar without its export known (11.11.2026)
        return [f"{rel}: a sidecar without the version mark (written by 0.2.0.dev8 or dev9): dentalct migrate, then "
                "deface again"]
    if set(doc) != _SIDE_KEYS:
        bad.append("its fields")
    pat = doc.get("patient") or {}
    if not isinstance(pat, dict) or set(pat) - _PATIENT_KEYS or pat.get("sex") not in (*volmeta.SEXES, None) or \
            not (pat.get("age") is None or volmeta.AGE.match(str(pat.get("age")))) or \
            pat.get("age_source") not in (*volmeta.AGE_SOURCES, None) or \
            pat.get("age_status") not in volmeta.AGE_STATUSES or \
            (pat.get("age_status") == "known") != (pat.get("age") is not None):
        bad.append("the patient's fields (only sex and age)")
    days = doc.get("days_from_anchor")             # negative: a study older than the patient's anchor (R-ANON-07)
    if not (days is None or (isinstance(days, int) and not isinstance(days, bool))):
        bad.append("the days")
    dev = doc.get("device") or {}
    known = known_device_strings()
    if not isinstance(dev, dict) or set(dev) - {"manufacturer", "model", "software_versions"} or \
            not all(_known(v, known) for v in dev.values()):
        bad.append("the device's fields (only strings of a device profile)")
    acq = doc.get("acquisition") or {}
    if not isinstance(acq, dict) or set(acq) - {"kvp", "tube_current_ma", "exposure_time_ms"} or \
            any(v is not None and not _NUMBERISH.match(str(v)) for v in acq.values()):
        bad.append("the acquisition's fields")
    geo = doc.get("geometry") or {}
    if not isinstance(geo, dict) or set(geo) - {"spacing_mm", "size_xyz", "fov_mm"} or any(
            not (isinstance(v, list) and len(v) == 3  # numeric: 3-vector
                 and all(isinstance(x, (int, float)) for x in v))
            for v in geo.values()):
        bad.append("the geometry's fields")
    deid = doc.get("deidentification") or {}
    if not isinstance(deid, dict) or set(deid) != {"profile", "defaced", "recognizable_visual_features", "defacing"} \
            or deid.get("profile") != volmeta.PROFILE:
        bad.append("the de-identification's fields")
    else:
        f = deid.get("defacing") or {}
        if not isinstance(f, dict) or set(f) != _DEFACING_KEYS or f.get("method") != METHOD or \
                f.get("labels_from") != "predict" or f.get("validation") != VALIDATION or \
                not all(_HEX64.match(str(f.get(k) or "")) for k in ("volume_sha256", "labels_sha256",
                                                                      "segmentation_input_sha256",
                                                                      "volume_file_sha256", "labels_file_sha256")):
            bad.append("the defacing record")
    return [f"{rel}: the sidecar has other content than the anonymiser and the defacing write ({', '.join(bad)})"] \
        if bad else []


# the warnings the anonymiser writes (anonymize.py), joined by "; ": anything else in the manifest is foreign text;
# the age warnings are this version's (volmeta.AGE_WARNINGS without the earlier texts: dentalct migrate first)
_AGE_WARNINGS = [w for w in volmeta.AGE_WARNINGS if w not in volmeta.OLD_AGE_WARNINGS]
_WARNING = (r"(?:\d+ 3D series in one study; the largest was taken|unusual voxel size \[[0-9., e\-]+\] mm|"
            r"large field of view: the face is in the volume, never publish it|"
            + "|".join(re.escape(w) for w in _AGE_WARNINGS) + ")")
_WARNINGS = re.compile(rf"^(?:{_WARNING}(?:; {_WARNING})*)?$")


def _manifest_problems(p: Path, rel: str, volumes: dict) -> list[str]:
    from .anonymize import MANIFEST_FIELDS

    try:
        with open(p, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
    except (OSError, UnicodeDecodeError, csv.Error):
        return [f"{rel}: unreadable"]
    if not rows or rows[0] != MANIFEST_FIELDS:
        return [f"{rel}: not the anonymiser's manifest (other columns)"]
    bad = 0
    known = known_device_strings()
    for r in rows[1:]:
        if len(r) != len(MANIFEST_FIELDS):
            bad += 1
            continue
        d = dict(zip(MANIFEST_FIELDS, r))
        ok = re.match(r"^[A-Z0-9]{8}$", d["anon_id"]) and re.match(r"^cbct\d*$", d["tag"]) and \
            d["file"] == f"{d['anon_id']}_{d['tag']}.nii.gz" and d["file"] in volumes and \
            d["sex"] in ("", *volmeta.SEXES) and (d["age"] == "" or volmeta.AGE.match(d["age"])) and \
            all(_NUMBERISH.match(d[k]) for k in ("kvp", "tube_current_ma", "exposure_time_ms")) and \
            all(re.match(r"^[0-9.;e\-]*$", d[k]) for k in ("spacing_mm", "size_xyz", "fov_mm")) and \
            re.match(r"^[A-Za-z0-9 \-]{0,40}$", d["pixel_type"]) and re.match(r"^-?\d+$|^$", d["days_from_anchor"]) and \
            d["paired_with_scans"] in ("", "yes") and \
            all(v == "" or _known(v, known) for v in (d["manufacturer"], d["model"])) and \
            _WARNINGS.match(d["warnings"])
        bad += not ok
    return [f"{rel}: {bad} row(s) are not the anonymiser's or name a volume that is not in the folder"] if bad else []


def _looks_like_dicom(p: Path) -> bool:
    try:
        with open(p, "rb") as fh:
            head = fh.read(132)
        return len(head) >= 132 and head[128:132] == b"DICM"  # numeric: the DICOM preamble (128 bytes and DICM)
    except OSError:
        return False
