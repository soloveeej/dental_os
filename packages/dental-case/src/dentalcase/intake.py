"""Intake: every file of an inbox gets a type from its content and one fate (phase 1b; PLT-ING-01…04).

No file disappears silently: the intake report lists every file of the inbox, by the intake's name and sha256,
with its type and its fate, and every file's bytes are kept in the case folder (or it is a duplicate of one that
is). The original file names stay only in the private mapping file `intake_private_mapping.csv` (a name the
repository guard keeps out of git; privacy rule 4).

Fates: `module_result` (a module's output, to `modules/`), `input` (study data for a module run, to `inputs/`),
`attachment` (to `attachments/`), `question` (several roles are possible: kept in `pending/` until the clinician's
answer names one), `duplicate` (the same sha256 as an earlier file: not processed twice), `quarantine` (a type the
platform does not take: kept in `quarantine/`, never processed). Phase 1b takes synthetic cases only (brief, rule
9): there is nothing to de-identify, and the platform never de-identifies by itself (PLT-ING-02).
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import shutil
import struct
from pathlib import Path

from . import adapters, roles, vocab

SCHEMA = "dental-case/intake/0.1"
EXT = {"dicom": "dcm", "nifti": "nii", "nifti_gz": "nii.gz", "stl": "stl", "ply": "ply", "obj": "obj",
       "module_output": "json", "json": "json", "jpeg": "jpg", "png": "png", "tiff": "tif", "pdf": "pdf",
       "zip": "zip", "unknown": "bin"}
IMAGE_ROLES = ["photo", "ceph", "attachment:panoramic", "attachment:periapical", "attachment:other"]
CANDIDATES = {"dicom": ["cbct", "tmj_mri", "ceph", "attachment:panoramic", "attachment:periapical", "attachment:msct"],
              "nifti": ["cbct", "tmj_mri", "attachment:msct"], "nifti_gz": ["cbct", "tmj_mri", "attachment:msct"],
              "stl": ["intraoral_scan", "face_scan", "attachment:other"],
              "ply": ["intraoral_scan", "face_scan", "attachment:other"],
              "obj": ["intraoral_scan", "face_scan", "attachment:other"],
              "jpeg": IMAGE_ROLES, "png": IMAGE_ROLES, "tiff": IMAGE_ROLES,
              "pdf": ["attachment:other"], "json": ["attachment:jaw_tracking", "attachment:other"]}
QUARANTINE = {"zip": "archive_not_unpacked", "unknown": "type_unknown"}   # archives: the modules' own imports unpack
SHORT = {"intraoral_scan": "scan", "cbct": "cbct", "ceph": "ceph", "tmj_mri": "tmj-mri", "photo": "photo",
         "face_scan": "face-scan"}
MODALITY_OF_MODULE = {m: k for k, m in vocab.MODULE_OF_MODALITY.items() if m}


class IntakeError(ValueError):
    pass


def file_type(raw: bytes) -> str:
    """The type of a file from its bytes alone (never its name)."""
    head = raw[:65536]
    if len(raw) >= 132 and raw[128:132] == b"DICM":
        return "dicom"
    if _nifti(raw):
        return "nifti"
    if raw[:2] == b"\x1f\x8b":
        try:
            with gzip.open(io.BytesIO(raw)) as g:
                inner = g.read(352)
        except (OSError, EOFError):
            return "unknown"
        return "nifti_gz" if _nifti(inner) else "unknown"
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if head[:5] == b"%PDF-":
        return "pdf"
    if head[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        return "zip"
    if head[:4] in (b"ply\n", b"ply\r"):
        return "ply"
    stripped = head.lstrip()
    if stripped[:5].lower() == b"solid" and b"facet" in head:
        return "stl"
    if len(raw) >= 84 and len(raw) == 84 + 50 * struct.unpack("<I", raw[80:84])[0]:
        return "stl"
    if stripped[:1] in (b"{", b"["):
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return "unknown"
        return "module_output" if _module_of(doc) else "json"
    try:
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        return "unknown"
    lines = [ln.split(maxsplit=1)[0] for ln in text.splitlines() if ln.strip()]
    if "v" in lines and "f" in lines and all(w in _OBJ_WORDS or w.startswith("#") for w in lines):
        return "obj"
    return "unknown"


_OBJ_WORDS = {"v", "vn", "vt", "vp", "f", "l", "o", "g", "s", "mtllib", "usemtl"}


def _nifti(raw: bytes) -> bool:
    if len(raw) < 348:
        return False
    for order in ("<", ">"):
        size = struct.unpack(order + "i", raw[:4])[0]
        if size == 348 and raw[344:348] in (b"n+1\x00", b"ni1\x00"):
            return True
        if size == 540 and len(raw) >= 8 and raw[4:8] in (b"n+2\x00", b"ni2\x00"):
            return True
    return False


def _module_of(doc) -> str | None:
    """The one module whose output this JSON is, by the adapters' own recognisers; None if none or several."""
    if not isinstance(doc, dict):
        return None
    owners = [m for m, own in adapters._OWN.items() if own(doc)]
    return owners[0] if len(owners) == 1 else None


def intake(inbox, case_dir, request: dict, actor: roles.Actor) -> dict:
    """Bring every file of `inbox` into `case_dir` and write `intake_report.json`, the private mapping and the
    manifest the builder reads. `request`: case_id, synthetic (must be true in phase 1b), answers (sha256 ->
    {"role", "study"?}), clinical_input. Returns the report."""
    roles.require(actor, "intake")
    if request.get("answers"):
        roles.require(actor, "answer_question")
    if request.get("synthetic") is not True:
        raise IntakeError("phase 1b takes synthetic cases only (brief, rule 9)")
    inbox, case_dir = Path(inbox), Path(case_dir)
    answers = request.get("answers") or {}
    files = sorted(p for p in inbox.rglob("*") if p.is_file())
    seen: dict[str, int] = {}
    entries, mapping = [], []
    counters: dict[str, int] = {}
    groups: dict[tuple, str] = {}
    studies: dict[str, dict] = {}

    def next_n(key: str) -> int:
        counters[key] = counters.get(key, 0) + 1
        return counters[key]

    def study_for(role: str, given: str | None) -> str:
        if given:
            if not _study_key_ok(given):
                raise IntakeError("a study key is lowercase letters, digits, '-' and '_' (at most 64)")
            return given
        prefix = SHORT.get(role) or "att-" + role.split(":", 1)[1].replace("_", "-")
        return f"{prefix}-{next_n('study:' + prefix)}"

    for n, path in enumerate(files, start=1):
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        kind = file_type(raw)
        e = {"n": n, "sha256": digest, "size": len(raw), "type": kind}
        if digest in seen:
            e.update(fate="duplicate", of=seen[digest])
        elif kind in QUARANTINE:
            e.update(fate="quarantine", reason=QUARANTINE[kind], path=f"quarantine/q-{n}.{EXT[kind]}")
        elif kind == "module_output":
            doc = json.loads(raw.decode("utf-8"))
            module = _module_of(doc)
            read = adapters.read_bytes(module, raw)
            ref = (read.fields.get("subject") or {}) if read.accepted else {}
            group = (module, ref.get("study_ref") or ref.get("pseudonym") or digest)
            if group not in groups:
                groups[group] = study_for(MODALITY_OF_MODULE[module], None)
            key = groups[group]
            e.update(fate="module_result", role=MODALITY_OF_MODULE[module], module=module, study_key=key,
                     path=f"modules/{key}/{module}-{next_n('mod:' + key + module)}.json")
        else:
            candidates = CANDIDATES[kind]
            answer = answers.get(digest) or {}
            role = answer.get("role") if answer.get("role") in candidates else (
                candidates[0] if len(candidates) == 1 else None)
            if role is None:
                e.update(fate="question", candidates=candidates, path=f"pending/p-{n}.{EXT[kind]}")
                if answer.get("role"):
                    e["reason"] = "answer_not_a_candidate"
            else:
                key = study_for(role, answer.get("study"))
                if role.startswith("attachment:") or role == "face_scan":
                    e.update(fate="attachment", role=role, study_key=key,
                             path=f"attachments/{key}-{next_n('att:' + key)}.{EXT[kind]}")
                else:
                    e.update(fate="input", role=role, study_key=key,
                             path=f"inputs/{key}/{SHORT[role]}-{next_n('in:' + key)}.{EXT[kind]}")
        if "path" in e:
            target = case_dir / e["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
        if e["fate"] in ("module_result", "input", "attachment"):
            s = studies.setdefault(e["study_key"], {"study_key": e["study_key"], "role": e["role"], "results": [],
                                                    "attachments": [], "inputs": []})
            if e["fate"] == "module_result":
                s["results"].append({"module": e["module"], "path": e["path"]})
            elif e["fate"] == "attachment":
                s["attachments"].append(e["path"])
            else:
                s["inputs"].append(e["path"])
        seen.setdefault(digest, n)
        entries.append(e)
        mapping.append({"n": n, "original": str(path.relative_to(inbox)), "intake": e.get("path", f"duplicate of {seen[digest]}")})
    manifest = {"case_id": request["case_id"], "synthetic": True,
                "studies": [_manifest_study(s) for s in studies.values()],
                "clinical_input": request.get("clinical_input")}
    report = {"schema": SCHEMA, "case_id": request["case_id"], "synthetic": True, "files": entries,
              "counts": {f: sum(1 for e in entries if e["fate"] == f) for f in
                         ("module_result", "input", "attachment", "question", "duplicate", "quarantine")},
              "deidentification": "not_needed_synthetic",
              "quality": {"attachment": "quality_not_checked", "module": "by_the_modules_own_rules"},
              "inputs": {s["study_key"]: s["inputs"] for s in studies.values() if s["inputs"]}}
    case_dir.mkdir(parents=True, exist_ok=True)
    (case_dir / "intake_report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    (case_dir / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    with open(case_dir / "intake_private_mapping.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["n", "original", "intake"])
        w.writeheader()
        w.writerows(mapping)
    return report


def _study_key_ok(key: str) -> bool:
    return bool(re.match(r"^[a-z][a-z0-9_-]{0,63}$", key))


def _manifest_study(s: dict) -> dict:
    role = s["role"]
    if role.startswith("attachment:"):
        return {"study_key": s["study_key"], "modality": "attachment", "attachment_kind": role.split(":", 1)[1],
                "results": [], "attachments": s["attachments"]}
    out = {"study_key": s["study_key"], "modality": role, "results": s["results"], "attachments": s["attachments"]}
    return out
