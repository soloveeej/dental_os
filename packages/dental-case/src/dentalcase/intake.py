"""Intake: every file of an inbox gets a type from its content and one fate (phase 1b; PLT-ING-01…04).

No file disappears silently: the intake report lists every file of every intake into the case, by the intake's name
and sha256, with its type and its fate, and every file's bytes are kept in the case folder (or it is a duplicate of
one that is). A later intake into the same case adds a batch: the earlier files, names and numbers stay, a file the
case holds already is a duplicate of it, and an answer may settle a question of an earlier batch. The original file
names stay only in the private mapping file `intake_private_mapping.csv` (a name the repository guard keeps out of
git; privacy rule 4); a file named like an anonymiser ID of dental-ct gets the mark `anonymiser_name` (the name
itself is not kept), which stops every CBCT of the case before dental-ct (PLT-RUN-03).

Fates: `module_result` (a module's output, to `modules/`), `input` (study data for a module run, to `inputs/`),
`attachment` (to `attachments/`), `question` (several roles are possible, or a part of a study whose study is not
named: kept in `pending/` until the clinician's answer settles it), `duplicate` (the same sha256 as an earlier file:
not processed twice), `quarantine` (a type the platform does not take: kept in `quarantine/`, never processed). An
answer of the assistant counts only with the clinician's confirmation, and an entry an answer settled says who
stands behind it (`answered_by`).

A module's own input files are known by their content too: dental-ct's phantom record (`ct_phantom.v1`) and the
anonymiser's sidecar (`ct_volume.*`), dental-ceph's landmarks file (`dentalceph-landmarks`). A part of a study (a
label map, a record, a sidecar) joins the study the answer names, never one guessed from names: two files are one
study only because the clinician says so (brief 10, hazard 1). A study holds one modality.

A face scan (phase 4; decision Д-94) enters only as dental-face's import made it: its result (`face_scan.v1`, a
module's output) and the surface that result names by sha256 - a PLY with exactly dental-face's header and size
(`views.face_counts`), kept as the study's attachment. A raw STL, OBJ or PLY is no candidate for a face scan: a
scanner's export may carry names in its comments and textures, and `dentalface import` reads the geometry alone. A
surface of dental-face whose result is not in the case waits as a question (`face_result_missing`) and is taken by
the intake that brings the result.

Phase 1b takes synthetic cases only (brief, rule 9): there is nothing to de-identify, and the platform never
de-identifies by itself (PLT-ING-02). The clinician's declarations do not come with the intake: `declare.py`.
"""
from __future__ import annotations

import csv
import fnmatch
import gzip
import hashlib
import io
import json
import re
import struct
from pathlib import Path

from . import adapters, build, manifest, review, roles, views, vocab

SCHEMA = "dental-case/intake/0.2"      # 0.2: batches, marks, answered_by (phase 1b review)
EXT = {"dicom": "dcm", "nifti": "nii", "nifti_gz": "nii.gz", "stl": "stl", "ply": "ply", "obj": "obj",
       "face_surface": "ply",
       "module_output": "json", "module_input": "json", "json": "json", "jpeg": "jpg", "png": "png", "tiff": "tif",
       "pdf": "pdf", "zip": "zip", "unknown": "bin"}
IMAGE_ROLES = ["photo", "ceph", "attachment:panoramic", "attachment:periapical", "attachment:other"]
CANDIDATES = {"dicom": ["cbct", "tmj_mri", "ceph", "attachment:panoramic", "attachment:periapical", "attachment:msct"],
              "nifti": ["cbct", "cbct_labels", "tmj_mri", "attachment:msct"],
              "nifti_gz": ["cbct", "cbct_labels", "tmj_mri", "attachment:msct"],
              "stl": ["intraoral_scan_upper", "intraoral_scan_lower", "attachment:other"],
              "ply": ["intraoral_scan_upper", "intraoral_scan_lower", "attachment:other"],
              "obj": ["intraoral_scan_upper", "intraoral_scan_lower", "attachment:other"],
              # a surface dental-face's import wrote: a face scan with the result that names it, never without
              "face_surface": ["face_scan", "attachment:other"],
              "jpeg": IMAGE_ROLES, "png": IMAGE_ROLES, "tiff": IMAGE_ROLES,
              "pdf": ["attachment:other"], "json": ["attachment:jaw_tracking", "attachment:other"]}
QUARANTINE = {"zip": "archive_not_unpacked", "unknown": "type_unknown"}   # archives: the modules' own imports unpack
SHORT = {"intraoral_scan_upper": "scan-upper", "intraoral_scan_lower": "scan-lower", "cbct": "cbct", "ceph": "ceph",
         "tmj_mri": "tmj-mri", "photo": "photo", "face_scan": "face-scan", "cbct_labels": "cbct-labels",
         "cbct_record": "cbct-record", "cbct_sidecar": "cbct-sidecar", "ceph_landmarks": "ceph-landmarks"}
STUDY_PREFIX = {"intraoral_scan": "scan", "cbct": "cbct", "ceph": "ceph", "tmj_mri": "tmj-mri", "photo": "photo",
                "face_scan": "face-scan"}
NEEDS_STUDY = ("cbct_labels", "cbct_record", "cbct_sidecar")    # parts of a study: the answer names their study
REQUEST_KEYS = {"case_id", "synthetic", "answers"}
MAPPING = "intake_private_mapping.csv"
PSEUDONYM = re.compile(r"(?=[0-9]{0,7}[A-Z])[A-Z0-9]{8}")    # the case schema's pseudonym (dentalct.ids' rule)
# dental-ct's own sign of a clinic CBCT: a name its anonymiser gives (8 capitals or digits, `_cbct` and a number)
ANONYMISER_NAME = re.compile(r"(?<![A-Za-z0-9])(?=[0-9]{0,7}[A-Z])[A-Z0-9]{8}_cbct[0-9]*(?![A-Za-z0-9])")
# the clinic's identifier tables and a header that names a person: the names and the header rule of the
# repository's guard (scripts/guard_private_files.py, CLAUDE.md rule 4); such a file is never taken into a case
PRIVATE_NAMES = ("ids.csv", "*_private.csv", "*mapping*.csv", "pairs.csv", "*_pairs.csv", "test_patients.txt")
PERSON_COLUMNS = re.compile(r"\b(patient[_ ]?name|surname|last[_ ]?name|first[_ ]?name|birth|dob|phone|"
                            r"прізвище|ім'?я|дата[_ ]народження|телефон)\b", re.IGNORECASE)
COUNTED = vocab.INTAKE_FATES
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
        return "face_surface" if views.face_counts(raw) is not None else "ply"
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
        # a module's own input first: dental-ct's records carry its `ct_` prefix as its outputs do
        return "module_input" if module_input_role(doc) else "module_output" if _module_of(doc) else "json"
    # an OBJ: every line of its first part begins with a word of the format, a vertex among them, and the file
    # holds a face line somewhere (a scan's faces come after tens of megabytes of vertices: the first part of a
    # large file holds none, and its last line may be cut)
    if len(raw) > len(head):
        head = head[:head.rfind(b"\n") + 1]
    try:
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        return "unknown"
    lines = [ln.split(maxsplit=1)[0] for ln in text.splitlines() if ln.strip()]
    if "v" in lines and all(w in _OBJ_WORDS or w.startswith("#") for w in lines) and (
            "f" in lines or b"\nf " in raw or b"\nf\t" in raw):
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


def module_input_role(doc) -> str | None:
    """The intake role of a module's own input file, known by its content; None for anything else."""
    if not isinstance(doc, dict):
        return None
    version = doc.get("schema_version")
    if version == "ct_phantom.v1":
        return "cbct_record"
    if isinstance(version, str) and version.startswith("ct_volume."):
        return "cbct_sidecar"
    if doc.get("format") == "dentalceph-landmarks":
        return "ceph_landmarks"
    return None


def _refusal(rel: str, raw: bytes, kind: str) -> tuple[str, list[str]] | None:
    """Why a file is not taken into the case at all (its bytes stay in the inbox only), and the mark it leaves: a
    table of the clinic's identifiers, or a text the platform would keep that may hold an identifier."""
    if any(fnmatch.fnmatch(Path(rel).name.lower(), pattern) for pattern in PRIVATE_NAMES):
        return "private_table", ["identifier_table"]
    if kind not in ("unknown", "json"):
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if PERSON_COLUMNS.search(text.splitlines()[0] if text else ""):
        return "private_table", ["identifier_table"]
    if adapters.suspect(text):
        return "identifier_suspect", []
    return None


def intake(inbox, case_dir, request: dict, actor: roles.Actor, confirmed_by: roles.Actor | None = None) -> dict:
    """Bring every file of `inbox` into `case_dir` as a new batch and write `intake_report.json` and the private
    mapping; the manifest and the case are made again (`manifest.refresh`). `request`: case_id (the case's
    pseudonym), synthetic (must be true in phase 1b), answers (sha256 -> {"role", "study"?}); answers of an
    assistant need `confirmed_by` a clinician. Returns the report."""
    roles.require(actor, "intake")
    if set(request) - REQUEST_KEYS:
        raise IntakeError(f"an intake request has the keys {sorted(REQUEST_KEYS)} (the clinician's declarations go "
                          "through declare.py)")
    case_id = request.get("case_id")
    if not isinstance(case_id, str) or PSEUDONYM.fullmatch(case_id) is None:
        raise IntakeError("a case id is a pseudonym: 8 capitals or digits with at least one capital")
    answers = request.get("answers") or {}
    answered_by = roles.confirmed(actor, confirmed_by, "answer_question") if answers else None
    if request.get("synthetic") is not True:
        raise IntakeError("phase 1b takes synthetic cases only (brief, rule 9)")
    for a in answers.values():
        if not isinstance(a, dict) or (a.get("study") is not None and not _study_key_ok(a["study"])):
            raise IntakeError("an answer is {'role': ..., 'study': ...}; a study key is lowercase letters, digits, "
                              "'-' and '_' (at most 64), one number of at most three digits, nothing like a date")
    inbox, case_dir = Path(inbox).resolve(), Path(case_dir).resolve()
    if inbox == case_dir or inbox in case_dir.parents or case_dir in inbox.parents:
        raise IntakeError("the inbox and the case folder lie apart: neither inside the other")
    old = manifest.report(case_dir)
    if old is not None and (old.get("schema") != SCHEMA or old.get("case_id") != case_id):
        raise IntakeError("the case folder holds another case, or a report of another format")
    entries = [dict(e) for e in old["files"]] if old else []
    batch = 1 + max((e.get("batch", 1) for e in entries), default=0)
    counters: dict[str, int] = {}
    groups: dict[tuple, str] = {}
    studies: dict[str, tuple] = {}
    seen: dict[str, int] = {}

    def bump(name: str, n: int) -> None:
        counters[name] = max(counters.get(name, 0), n)

    def next_n(name: str) -> int:
        counters[name] = counters.get(name, 0) + 1
        return counters[name]

    for e in entries:                      # what the earlier batches made stays as it is
        if e["fate"] != "duplicate":
            seen.setdefault(e["sha256"], e["n"])
        key = e.get("study_key")
        if not key:
            continue
        studies.setdefault(key, manifest.modality_of_role(e["role"]))
        m = re.fullmatch(r"(.+)-([0-9]+)", key)
        if m:
            bump("study:" + m.group(1), int(m.group(2)))
        m = re.fullmatch(rf"(?:modules/{re.escape(key)}/{re.escape(e.get('module') or '')}|attachments/"
                         rf"{re.escape(key)}|inputs/{re.escape(key)}/[a-z-]+)-([0-9]+)\..+", e["path"])
        if m:
            bump({"module_result": f"mod:{key}{e.get('module')}", "attachment": f"att:{key}",
                  "input": f"in:{key}"}[e["fate"]], int(m.group(1)))
        if e["fate"] == "module_result":
            read = adapters.read(e["module"], case_dir / e["path"])
            ref = (read.fields.get("subject") or {}) if read.accepted else {}
            groups[(e["module"], ref.get("study_ref") or ref.get("pseudonym") or e["sha256"])] = key

    # study keys an answer names are taken before any is made up, so that a made-up key never joins another study
    taken = set(studies) | {a["study"] for a in answers.values() if isinstance(a.get("study"), str)}
    # a study the answers name with two modalities: every file answered into it stays a question (not the first
    # file by name order taking the study)
    named: dict[str, set] = {}
    for a in answers.values():
        if isinstance(a.get("study"), str) and isinstance(a.get("role"), str):
            try:
                named.setdefault(a["study"], set()).add(manifest.modality_of_role(a["role"]))
            except KeyError:
                pass
    contested = {k for k, mods in named.items() if len(mods) > 1}

    def study_for(role: str, given: str | None) -> str:
        if given:
            return given
        modality = manifest.modality_of_role(role)
        prefix = STUDY_PREFIX[modality[0]] if modality[0] != "attachment" else \
            "att-" + role.split(":", 1)[1].replace("_", "-")
        key = f"{prefix}-{next_n('study:' + prefix)}"
        while key in taken:
            key = f"{prefix}-{next_n('study:' + prefix)}"
        taken.add(key)
        return key

    used: set[str] = set()
    # the surfaces dental-face's results name (decision Д-94), by sha256 -> the result's group: of the case's earlier
    # batches here, of this inbox as its results come (a surface is placed once every file of the inbox is seen)
    face_named: dict[str, tuple] = {}

    def name_surface(read: adapters.Read, group: tuple) -> None:
        if read.accepted and read.fields["kind"] == "face_scan":
            face_named.setdefault(read.fields["observations"]["surface_sha256"], group)

    for e in entries:
        if e["fate"] == "module_result" and e.get("module") == "dental-face":
            read = adapters.read("dental-face", case_dir / e["path"])
            ref = (read.fields.get("subject") or {}) if read.accepted else {}
            name_surface(read, ("dental-face", ref.get("study_ref") or ref.get("pseudonym") or e["sha256"]))

    def place(e: dict, kind: str, raw: bytes) -> None:
        """The fate of study data (not a module output) by its candidate roles and the answer for it."""
        candidates = [module_input_role(json.loads(raw.decode("utf-8")))] if kind == "module_input" \
            else CANDIDATES[kind]
        answer = answers.get(e["sha256"]) or {}
        if answer:
            used.add(e["sha256"])
        if kind == "face_surface":
            _place_face_surface(e, answer)
            return
        role = answer.get("role") if answer.get("role") in candidates else (
            candidates[0] if len(candidates) == 1 else None)
        reason = "answer_not_a_candidate" if answer.get("role") and role is None else None
        if answer.get("role") == "face_scan" and kind in ("stl", "ply", "obj"):
            reason = "face_scan_not_imported"       # a raw mesh: `dentalface import` reads its geometry first
        key = None
        if role is not None and role in NEEDS_STUDY and not answer.get("study"):
            role, reason = None, "study_not_named"
        elif role is not None:
            key = study_for(role, answer.get("study"))
            modality = manifest.modality_of_role(role)
            if key in contested or studies.get(key, modality) != modality:
                role, reason = None, "study_of_another_modality"
        for k in ("role", "study_key", "path", "candidates", "reason", "answered_by"):
            e.pop(k, None)
        if role is None:
            e.update(fate="question", candidates=candidates, path=f"pending/p-{e['n']}.{EXT[kind]}")
            if reason:
                e["reason"] = reason
            return
        studies.setdefault(key, manifest.modality_of_role(role))
        if role.startswith("attachment:") or role == "face_scan":
            e.update(fate="attachment", role=role, study_key=key,
                     path=f"attachments/{key}-{next_n('att:' + key)}.{EXT[kind]}")
        else:
            e.update(fate="input", role=role, study_key=key,
                     path=f"inputs/{key}/{SHORT[role]}-{next_n('in:' + key)}.{EXT[kind]}")
        if answer.get("role") == role:
            e["answered_by"] = answered_by

    def _place_face_surface(e: dict, answer: dict) -> None:
        """A surface dental-face's import wrote: a face scan in the study of the result that names it by sha256 - the
        result's own study, whatever an answer says of the surface; without such a result a question
        (`face_result_missing`), unless the clinician answers that it is another attachment."""
        for k in ("role", "study_key", "path", "candidates", "reason", "answered_by"):
            e.pop(k, None)
        group = face_named.get(e["sha256"])
        if group is not None:
            if group not in groups:
                groups[group] = study_for("face_scan", None)
            key = groups[group]
            if studies.get(key, ("face_scan", None))[0] == "face_scan" and key not in contested:
                studies.setdefault(key, ("face_scan", None))
                e.update(fate="attachment", role="face_scan", study_key=key,
                         path=f"attachments/{key}-{next_n('att:' + key)}.ply")
                if answer.get("role") not in (None, "face_scan") or answer.get("study") not in (None, key):
                    used.discard(e["sha256"])       # an answer that says otherwise is reported as not applied
                return
            e.update(fate="question", candidates=CANDIDATES["face_surface"], path=f"pending/p-{e['n']}.ply",
                     reason="study_of_another_modality")
            return
        if answer.get("role") == "attachment:other":
            key = study_for("attachment:other", answer.get("study"))
            if key in contested or studies.get(key, ("attachment", "other")) != ("attachment", "other"):
                e.update(fate="question", candidates=CANDIDATES["face_surface"], path=f"pending/p-{e['n']}.ply",
                         reason="study_of_another_modality")
                return
            studies.setdefault(key, ("attachment", "other"))
            e.update(fate="attachment", role="attachment:other", study_key=key,
                     path=f"attachments/{key}-{next_n('att:' + key)}.ply", answered_by=answered_by)
            return
        e.update(fate="question", candidates=CANDIDATES["face_surface"], path=f"pending/p-{e['n']}.ply",
                 reason="face_result_missing")

    # an answer may settle a question of an earlier batch: the file is copied to its place now and leaves pending/
    # only once the new report is stored, so that an intake stopped half-way leaves the old report true
    moved: list[tuple[int, str, str]] = []
    for e in entries:
        if e["fate"] == "question" and e["sha256"] in answers:
            pending = e["path"]
            raw = (case_dir / pending).read_bytes()
            place(e, e["type"], raw)
            if e["fate"] != "question":
                build._atomic_write(case_dir / e["path"], raw)
                moved.append((e["n"], pending, e["path"]))
                e["settled_in_batch"] = batch

    new: list[tuple[dict, str]] = []            # this batch's entries with the names their files came under
    deferred: list[tuple[dict, bytes]] = []     # dental-face's surfaces: placed once every result of the inbox is seen
    n0 = max((e["n"] for e in entries), default=0)
    for n, path in enumerate(sorted(p for p in inbox.rglob("*") if p.is_file()), start=n0 + 1):
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        kind = file_type(raw)
        rel = str(path.relative_to(inbox))
        e = {"n": n, "batch": batch, "sha256": digest, "size": len(raw), "type": kind}
        marks = ["anonymiser_name"] if ANONYMISER_NAME.search(rel) else []
        refusal = _refusal(rel, raw, kind)
        if refusal:                             # never into the case folder, not even as a duplicate's copy
            e.update(fate="refused", reason=refusal[0])
            marks += refusal[1]
        elif digest in seen:
            e.update(fate="duplicate", of=seen[digest])
        elif kind in QUARANTINE:
            e.update(fate="quarantine", reason=QUARANTINE[kind], path=f"quarantine/q-{n}.{EXT[kind]}")
        elif kind == "module_output":
            module = _module_of(json.loads(raw.decode("utf-8")))
            read = adapters.read_bytes(module, raw)
            ref = (read.fields.get("subject") or {}) if read.accepted else {}
            if (read.rejection or {}).get("code") == "clinic_study_without_protocol":
                marks.append("clinic_result")       # a module's result of a clinic study: a sign of clinic data
            group = (module, ref.get("study_ref") or ref.get("pseudonym") or digest)
            name_surface(read, group)
            modality = MODALITY_OF_MODULE[module]
            answer = answers.get(digest) or {}
            asked = answer.get("study")
            # the clinician may name the study of a module's result (phase 2: a scan's dental-seg document joins the
            # visit of its mesh); the answer holds only for a study of the result's modality, also as other answers
            # name it
            if asked and answer.get("role") in (None, modality) and asked not in contested \
                    and named.get(asked, {(modality, None)}) == {(modality, None)} \
                    and studies.get(asked, (modality, None))[0] == modality:
                key = asked
                taken.add(key)
                used.add(digest)
                groups.setdefault(group, key)
            else:
                if group not in groups:
                    groups[group] = study_for(modality, None)
                key = groups[group]
            studies.setdefault(key, (modality, None))
            e.update(fate="module_result", role=modality, module=module, study_key=key,
                     path=f"modules/{key}/{module}-{next_n('mod:' + key + module)}.json")
            if key == asked:
                e["answered_by"] = answered_by
        elif kind == "face_surface":
            deferred.append((e, raw))
        else:
            place(e, kind, raw)
        if marks:
            e["marks"] = sorted(set(marks))
        if "path" in e:
            build._atomic_write(case_dir / e["path"], raw)       # the bytes that were hashed, not a second read
        seen.setdefault(digest, n)
        entries.append(e)
        new.append((e, rel))
    for e, raw in deferred:
        place(e, "face_surface", raw)
        build._atomic_write(case_dir / e["path"], raw)
    # a surface of an earlier batch that waited for its result (`face_result_missing`) is taken by the intake that
    # brings the result
    for e in entries:
        if e["fate"] == "question" and e["type"] == "face_surface" and e.get("batch", 1) < batch \
                and e["sha256"] in face_named:
            pending = e["path"]
            raw = (case_dir / pending).read_bytes()
            place(e, "face_surface", raw)
            if e["fate"] != "question":
                build._atomic_write(case_dir / e["path"], raw)
                moved.append((e["n"], pending, e["path"]))
                e["settled_in_batch"] = batch
    mapping = [{"n": e["n"], "original": rel, "intake": e.get("path") or (
        f"duplicate of {e['of']}" if e["fate"] == "duplicate" else e["fate"])} for e, rel in new]
    not_applied = []                            # an answer that settled nothing is said, not dropped
    held = {e["sha256"]: e for e in entries if e["fate"] in ("module_result", "input", "attachment")}
    for digest, answer in sorted(answers.items()):
        if digest in used:
            continue
        e = held.get(digest)
        if e is None:
            not_applied.append({"sha256": digest, "reason": "no_such_file"})
        elif e["fate"] == "module_result" and answer.get("study") not in (None, e["study_key"]):
            # a module's result answered into a study of another modality, or of another kind of answer
            not_applied.append({"sha256": digest, "reason": "study_of_another_modality"})
        elif answer.get("role") != e["role"] or answer.get("study") not in (None, e["study_key"]):
            not_applied.append({"sha256": digest, "reason": "already_settled"})
    inputs: dict[str, list] = {}
    for e in entries:
        if e["fate"] == "input":
            inputs.setdefault(e["study_key"], []).append(e["path"])
    report = {"schema": SCHEMA, "case_id": case_id, "synthetic": True, "batches": batch, "files": entries,
              "counts": {f: sum(1 for e in entries if e["fate"] == f) for f in COUNTED},
              "answers_not_applied": not_applied,
              "deidentification": "not_needed_synthetic",
              "quality": {"attachment": "quality_not_checked", "module": "by_the_modules_own_rules"},
              "inputs": inputs}
    case_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    if (case_dir / MAPPING).is_file():
        with open(case_dir / MAPPING, encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f) if int(r["n"]) <= n0]      # not the rows of a batch never stored
    where = {n: new for n, _, new in moved}
    for r in rows:
        r["intake"] = where.get(int(r["n"]), r["intake"])
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["n", "original", "intake"], lineterminator="\n")
    w.writeheader()
    w.writerows(rows + mapping)
    build._atomic_write(case_dir / MAPPING, buf.getvalue().encode("utf-8"))
    build._atomic_write(case_dir / manifest.REPORT, (json.dumps(report, indent=1) + "\n").encode("utf-8"))
    for _, pending, _ in moved:
        (case_dir / pending).unlink(missing_ok=True)
    manifest.refresh(case_dir)
    return report


def _study_key_ok(key) -> bool:
    """A study key an answer names: a short name of lowercase letters, digits, `_` and `-` that looks like no date or
    identifier - screened as a clinician's note is, with one run of at most three digits (`review.key_suspect`): a
    study key reaches the journal, the access log and the page (the review and its re-check of 01.12)."""
    return isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", key) is not None \
        and not review.key_suspect(key)
