"""The folder that goes to the cloud, and its only writer (decision 2026-11-03, item 10).

* A cloud folder is marked by the file ``.tmjmri-cloud`` at its root
  (``tmjmri dataset cloud-init``). ``tmjmri convert``, ``tmjmri dataset import`` (its output,
  its local-only folder and the key store), ``inventory``, ``phi-audit``, ``examples`` and
  ``localize define`` refuse to write into it or below it.
  Every other command that writes files refuses targets inside a cloud folder as well
  (``refuse_cloud_target``); links and ``..`` are resolved first.
* ``tmjmri dataset export`` is the only writer. Before it copies an imported dataset it checks,
  itself, what the clinician's rules require for anything that leaves the machine
  (answers of 2026-10-29, question 4; decision 2026-11-03, items 7 and 10):
  - the dataset verifies against ``files.sha256`` and its data card (``integrity``), the card
    against its schema and ``data_card.md`` against the card;
  - the stage-1 gate is met, except for reasons an export may accept (no TMJ labels, e.g.
    pre-training data); the pixels were screened for burned-in text (``--ocr``); zero PHI
    findings in the output; the licence allows cloud processing;
  - PHI audit of every file again: only the expected file types, no DICOM file, NIfTI headers
    without text, extensions or extra bytes, sidecars with technical keys only, no local-only
    file, every image and mask belongs to a kept item;
  - face check of every image again from the shareable records: the face risk is recomputed
    from the recorded joint reference, and a volume with a face risk must be zero anterior to
    the cut plane in every frame; a 2D export must be within the width limit of its plane.
    A 2D export without a pixel size passes only when the dataset is published (decision
    2026-11-05, item 3; 2026-11-06, item 1: no anatomical scale); a volume whose voxel size is
    unknown does not pass.
  Anything that fails stops the export before a byte is written.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from ..deid import face as F

MARKER = ".tmjmri-cloud"
SHAREABLE_SUFFIXES = (".nii.gz", ".json", ".jsonl", ".md", ".sha256")
LOCAL_ONLY_NAMES = {"map.csv", "checksums.sha256", "received_files.csv", "ocr_findings.csv",
                    "notice_to_platform.txt", "platform_notice_items.csv"}
# gate reasons an export may accept: unlabelled data (e.g. pre-training); never privacy,
# provenance, classification or split reasons (same rule as integrity.ACCEPTABLE_GATE_REASONS)
EXPORT_ACCEPTABLE_GATE_REASONS = ("no_tmj_labels",)


class CloudFolderError(RuntimeError):
    """Writing into the cloud folder was refused, or an export check failed."""


def _candidates(path: Path) -> list[Path]:
    """Where a write to ``path`` can land: the path with ``..`` removed lexically, and the
    deepest existing ancestor resolved through links (the rest does not exist yet)."""
    p = Path(path).expanduser().absolute()
    lexical = Path(os.path.normpath(str(p)))
    q = p
    while not q.exists() and q != q.parent:
        q = q.parent
    physical = q.resolve()
    out = []
    for start in (lexical, physical):
        out += [start, *start.parents]
    return out


def cloud_root_of(path: str | Path) -> Path | None:
    """The cloud folder that contains ``path`` (or is it), if any, links and ``..`` included."""
    for q in _candidates(Path(path)):
        try:
            if (q / MARKER).is_file():
                return q.resolve()
        except OSError:
            continue
    return None


def refuse_cloud_target(path: str | Path | None, writer: str) -> None:
    """Writers other than the exporter must not write into a cloud folder."""
    if path is None:
        return
    root = cloud_root_of(path)
    if root is not None:
        raise CloudFolderError(f"{writer} does not write into the cloud folder; only 'tmjmri dataset export' does "
                               "(decision 2026-11-03, item 10)")


def init_cloud_folder(path: str | Path) -> Path:
    folder = Path(path).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / MARKER
    if not marker.exists():
        marker.write_text(json.dumps({"purpose": "folder synchronised to the cloud; written only by "
                                                 "'tmjmri dataset export'",
                                      "created": _dt.date.today().isoformat()}, indent=2) + "\n", encoding="utf-8")
    return folder


# ------------------------------------------------------------------------------ checks
def _phi_problems(folder: Path) -> list[str]:
    from ..ingest.convert import SIDECAR_KEYS
    from .imageio import nifti_header_facts
    from .importer import TECH_KEYS

    problems = []
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder).as_posix()
        if p.is_symlink():
            problems.append(f"link:{rel}")
            continue
        if p.is_dir():
            continue
        with open(p, "rb") as fh:
            head = fh.read(132)
        if head[128:132] == b"DICM":                   # whatever its name
            problems.append(f"dicom_file:{rel}")
            continue
        if p.name in LOCAL_ONLY_NAMES:
            problems.append(f"local_only_file:{rel}")
            continue
        if rel.startswith("qa/") and p.suffix == ".png":
            continue                                   # QA sheets are not exported (below)
        if not p.name.endswith(SHAREABLE_SUFFIXES):
            problems.append(f"unexpected_file_type:{rel}")
            continue
        if p.name.endswith(".nii.gz"):
            try:
                facts = nifti_header_facts(p)
            except Exception:
                problems.append(f"unreadable_nifti:{rel}")
                continue
            if facts["text_fields_present"] or facts["extensions"] or facts.get("vox_offset") != 352:
                problems.append(f"nifti_header_text:{rel}")
        elif p.parent.parent.name == "images" and p.name.endswith(".json"):
            try:
                keys = set(json.loads(p.read_text(encoding="utf-8")))
            except (ValueError, UnicodeDecodeError):
                problems.append(f"unreadable_sidecar:{rel}")
                continue
            if keys - SIDECAR_KEYS - TECH_KEYS:
                problems.append(f"sidecar_key_not_allowed:{rel}")
    return problems


def _declared_pixel_2d(sidecar: Path, shape: tuple[int, ...]) -> float | None:
    """The pixel size of a written 2D export for the width check: the size its source declared,
    when the written raster (shape[0] columns, shape[1] rows) is exactly the declared matrix —
    or, for a size per axis, the raster that matrix gives once resampled to square pixels
    (``sources.square_raster``; decisions 2026-11-08, item 1, and 2026-11-08 evening, item 2).
    Else None."""
    from .sources import declared_spacing, square_raster

    try:
        doc = json.loads(sidecar.read_text(encoding="utf-8"))
        spacing = declared_spacing({"pixel_spacing_mm": doc.get("PixelSpacingDeclared")})
        matrix = doc.get("ImageMatrixDeclared")
        if not spacing or not matrix or len(shape) < 2:
            return None
        cols, rows, px = square_raster(int(matrix[0]), int(matrix[1]), spacing)
        return px if [int(shape[0]), int(shape[1])] == [cols, rows] else None
    except (OSError, ValueError, TypeError, KeyError, IndexError, UnicodeDecodeError, AttributeError, ZeroDivisionError):
        return None


def _face_problems(folder: Path, published: bool = False, spacing_unknown_2d: bool = False) -> list[str]:
    from .imageio import load_nifti

    problems = []
    listed: set[str] = set()
    for line in (folder / "items.jsonl").read_text(encoding="utf-8").splitlines():
        it = json.loads(line)
        if it.get("excluded") or not it.get("outputs"):
            continue
        listed |= set(it["outputs"])
        listed |= {o[:-7] + ".json" for o in it["outputs"] if o.endswith(".nii.gz") and o.startswith("images/")}
        face = it.get("face") or {}
        for rel in it["outputs"]:
            if not rel.startswith("images/"):
                continue
            data, aff, facts = load_nifti(folder / rel)
            ref_doc = face.get("joint_reference")
            if face.get("dims") == 2 or face.get("basis", "").startswith("single_2d_slice"):
                # the width of a 2D export, recomputed: the pixel size its source declared, only on
                # a raster of the declared matrix (decision 2026-11-08, item 1), read again from the
                # sidecar and the file itself; unknown when the card or the record says so (the
                # most cautious); 'published' comes from the card, not the record
                pixel_mm = _declared_pixel_2d(folder / (rel[:-7] + ".json"), data.shape)
                if spacing_unknown_2d or face.get("spacing") == "unknown":
                    pixel_mm = None
                risk = F.face_risk(data.shape, aff, None, n_dims_image=2, spacing_known=pixel_mm is not None,
                                   plane=(it.get("attributes") or {}).get("plane"), published=published,
                                   pixel_mm_2d=pixel_mm)
                if risk["risk"] != "no":
                    problems.append(f"face_risk_2d:{rel}")
                continue
            if not ref_doc:
                problems.append(f"no_joint_reference_recorded:{rel}")
                continue
            if not facts["spacing_known"]:            # never measured against the joints in "pixels"
                problems.append(f"voxel_size_unknown:{rel}")
                continue
            ref = F.JointReference({s: np.asarray(c, dtype=float) for s, c in ref_doc["centers_lps_mm"].items()})
            risk = F.face_risk(data.shape, aff, ref)
            if risk["risk"] == "no":
                continue
            try:
                check, _ = F.deface(np.ones(data.shape[:3], dtype=np.uint8), aff, ref, fill=0)
            except F.CutCrossesJointBox:              # such a volume is never exported
                problems.append(f"face_cut_would_cross_joint_box:{rel}")
                continue
            vol = np.asarray(data)
            if vol.ndim == 2:
                vol = vol[..., None]
            if np.any(vol[check == 0] != 0):           # every frame of a 4D volume
                problems.append(f"face_not_removed:{rel}")
    for sub in ("images", "masks"):                    # an image no kept item lists is never checked
        for p in sorted((folder / sub).rglob("*")) if (folder / sub).is_dir() else []:
            rel = p.relative_to(folder).as_posix()
            if p.is_file() and rel not in listed:
                problems.append(f"file_not_in_items:{rel}")
    return problems


def export_dataset(dataset_dir: str | Path, cloud_dir: str | Path) -> dict[str, Any]:
    """Copy one imported dataset into the cloud folder after the checks above."""
    from .integrity import DatasetIntegrityError, verify_dataset

    src = Path(dataset_dir)
    if cloud_root_of(cloud_dir) is None:
        raise CloudFolderError("the target is not a cloud folder (create it with 'tmjmri dataset cloud-init')")
    if cloud_root_of(src) is not None:
        raise CloudFolderError("the dataset already lies in a cloud folder")
    if src.name.endswith(".private") or (src / "map.csv").exists():
        raise CloudFolderError("this is a local-only folder; it never goes to the cloud")
    try:
        v = verify_dataset(src)
    except DatasetIntegrityError as exc:
        raise CloudFolderError(f"the dataset does not verify: {exc}") from None
    from ..schemas import validation_errors
    from .card import render_markdown

    card = json.loads((src / "data_card.json").read_text(encoding="utf-8"))
    reasons = []
    if validation_errors("data_card", card):
        reasons.append("data_card_not_valid")
    elif (src / "data_card.md").read_text(encoding="utf-8") != render_markdown(card):
        reasons.append("data_card_md_differs_from_the_card")
    else:
        if card["phi"]["leaks"] or not card["gate_stage1"]["zero_phi_leaks"]:
            reasons.append("phi_findings_in_output")
        if card["licence"].get("cloud_processing") not in ("allowed", "allowed_in_writing"):
            reasons.append("licence_does_not_allow_cloud_processing")
        if not card["import"]["options"].get("ocr"):
            reasons.append("pixels_not_screened_for_burned_in_text")
        unmet = [r for r in card["gate_stage1"]["reasons"] if r not in EXPORT_ACCEPTABLE_GATE_REASONS]
        if unmet:
            reasons.append("gate_not_met:" + "+".join(unmet))
    if reasons:
        raise CloudFolderError("not exported: " + ", ".join(reasons))
    problems = _phi_problems(src) + _face_problems(
        src, published=card["dataset"]["access"] == "open",
        spacing_unknown_2d="pixel_spacing_unknown_mm_outputs_not_assessable" in card["limitations"])
    if problems:
        raise CloudFolderError(f"not exported: {len(problems)} problem(s) found by the exporter's own checks: "
                               + ", ".join(sorted({p.split(':')[0] for p in problems})))
    target = Path(cloud_dir) / v["dataset_id"]
    if target.exists():
        raise CloudFolderError("the cloud folder holds this dataset already: remove it there first")
    partial = target.with_name(f".{target.name}.partial")
    if partial.exists():
        shutil.rmtree(partial)
    shutil.copytree(src, partial, ignore=shutil.ignore_patterns("qa"))
    try:
        verify_dataset(partial)
    except DatasetIntegrityError as exc:
        shutil.rmtree(partial, ignore_errors=True)
        raise CloudFolderError(f"the copy does not verify: {exc}") from None
    partial.rename(target)
    return {"dataset_id": v["dataset_id"], "dataset_sha256": v["dataset_sha256"], "files": v["files"],
            "target": str(target)}
