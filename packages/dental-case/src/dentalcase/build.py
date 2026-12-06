"""Assemble a case document from an intake manifest (requirements PLT-CASE-01…03, PLT-PROF-01).

The manifest names the case, its studies and, for each study, the module output files and attachments that
belong to it, and the clinician's declarations. Identity comes from the manifest (brief 4.3); its cross-checks
come with phase 2 (PLT-ID-01). Paths are relative to the case folder and are names the intake made from the
study key, the module and a number (`modules/cbct/dental-ct-1.json`, `attachments/face-scan-1.ply`), or names the
orchestrator made for what its runs wrote (`modules/cbct/dental-ct-run-1.json`): an export's own file name never
enters the case document (privacy rule 4).

A face scan (phase 4): the study's state is its accepted `face_scan` result's own - never the manifest's; the surface
dental-face wrote is the study's attachment that result names by sha256, and only then a file for display (decisions
Д-94, Д-95).

`write(case_dir, doc)` keeps every earlier version: a new input is a new case version that names the previous
one by its sha256, and a stored version is never overwritten (PLT-CASE-03). Writes are atomic and one at a time
(a lock file). `changed_inputs(case_dir, doc)` names the files whose bytes no longer match the version that read
them; `verify(case_dir)` rebuilds the case from its manifest and files and says whether the stored version is it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from functools import lru_cache
from importlib import resources
from pathlib import Path

import yaml

from . import (__version__, adapters, capabilities, case, faces, locks, params as P, registration, review, views,
               vocab)

MODULE_PATH = re.compile(r"modules/(?P<study>[a-z][a-z0-9_-]{0,63})/(?:with-(?P<partner>[a-z][a-z0-9_-]{0,63})/)?"
                         r"(?P<module>dental-(?:seg|ct|ceph|tmj-mri|photo|face))(?:-run)?-[0-9]{1,4}\.json")
ATTACHMENT_PATH = re.compile(r"attachments/(?P<study>[a-z][a-z0-9_-]{0,63})-[0-9]{1,4}\.[a-z0-9]{1,8}"
                             r"(\.[a-z0-9]{1,4})?")         # both matched whole (fullmatch)
VIEW_PATH = re.compile(r"views/(?P<study>[a-z][a-z0-9_-]{0,63})/(?:with-(?P<partner>[a-z][a-z0-9_-]{0,63})/)?"
                       r"dental-ct-run-(?P<n>[0-9]{1,4})-(?:report\.html|surface-(?P<structure>[a-z][a-z0-9_]{0,40})"
                       r"\.stl)")                    # matched whole (fullmatch); the schema's view_path
MANIFEST_KEYS = {"case_id", "synthetic", "studies", "clinical_input", "review"}
STUDY_KEYS = {"study_key", "modality", "attachment_kind", "results", "attachments"}
PER_STUDY = ("dentition_stage", "age_at_study", "mandible_state", "days_from_anchor")   # declared per study
# what the case waits for of a face scan is its day alone (decision Д-101; brief 5.8: no needless request): no
# output of a face scan reads the dentition stage, the age or the mandible's state - they may be declared, and are
# not asked for. The reason said with each: the stage and the age have no meaning for a face scan's results; the
# mandible's state is the study's own as of any other (brief 5.3 names the face scan), `unknown` until declared, and
# is not asked only because no output of this version reads it - never «не застосовно» (decision Д-124)
NOT_AWAITED = {"face_scan": {"dentition_stage": {"reason": "not_applicable"},
                             "age_at_study": {"reason": "not_applicable"},
                             "mandible_state": {"reason": "not_implemented_in_this_version",
                                                "codes": ["read_by_no_output"]}}}
LOCK = "case.lock"
WRITE_WAIT = 30.0          # seconds a write of the case waits for another one (a write takes far less)


class ManifestError(ValueError):
    pass


@lru_cache(maxsize=None)
def profiles() -> dict:
    return yaml.safe_load(resources.files("dentalcase").joinpath("profiles.yaml").read_text(encoding="utf-8"))


def _check_manifest(m: dict, profile: str) -> None:
    if profile not in vocab.PROFILES:
        raise ManifestError(f"unknown profile {profile!r}")
    if set(m) - MANIFEST_KEYS or not {"case_id", "synthetic", "studies"} <= set(m):
        raise ManifestError(f"manifest keys must be {sorted(MANIFEST_KEYS)} (clinical_input optional)")
    spec = profiles()["profiles"][profile]
    keys = [s["study_key"] for s in m["studies"]]
    if len(keys) != len(set(keys)):
        raise ManifestError("duplicate study keys")
    for s in m["studies"]:
        key = s["study_key"]
        if set(s) - STUDY_KEYS:
            raise ManifestError(f"study {key}: unknown keys {sorted(set(s) - STUDY_KEYS)}")
        if s["modality"] not in vocab.MODALITIES + ("attachment",):
            raise ManifestError(f"study {key}: unknown modality")
        if s["modality"] == "face_scan" and not spec["face_scan"]:
            raise ManifestError(f"study {key}: the {profile} profile takes no face scan (decision Р-6)")
        if s["modality"] == "attachment" and s.get("attachment_kind") not in spec["attachment_kinds"]:
            raise ManifestError(f"study {key}: the {profile} profile takes no attachment of this kind")
        for r in s.get("results", []):
            if r["module"] != vocab.MODULE_OF_MODALITY.get(s["modality"]):
                raise ManifestError(f"study {key}: {r['module']} does not analyse {s['modality']}")
            g = MODULE_PATH.fullmatch(r["path"])
            if not g or g["study"] != key or g["module"] != r["module"] or \
                    (g["partner"] is not None and (r["module"] != "dental-ct" or "-run-" not in r["path"])):
                raise ManifestError(f"study {key}: a module file is named modules/{key}/{r['module']}-<n>.json "
                                    "by the intake (or -run-<n>.json, with-<scan study>/dental-ct-run-<n>.json for "
                                    "dental-ct's fusion, by the orchestrator)")
            _check_views(key, g, r)
            given = r.get("given", [])
            if set(r) - {"module", "path", "given", "run_failed", "views"} or not isinstance(given, list) or not all(
                    isinstance(x, dict) and set(x) == {"role", "sha256"} and x["role"] in vocab.GIVEN_ROLES
                    and isinstance(x["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", x["sha256"]) for x in given) \
                    or r.get("run_failed", True) is not True:
                raise ManifestError(f"study {key}: a result names its module, its path and the files given to it")
        for p in s.get("attachments", []):
            g = ATTACHMENT_PATH.fullmatch(p)
            if not g or g["study"] != key:
                raise ManifestError(f"study {key}: an attachment is named attachments/{key}-<n>.<ext> by the intake")
    rv = m.get("review", {"decisions": [], "journal_head": None})
    if not isinstance(rv, dict) or set(rv) != {"decisions", "journal_head"} or not isinstance(rv["decisions"], list) \
            or any(review.case_entry_problems(d) for d in rv["decisions"]):
        raise ManifestError("the review names the decisions in force of the review journal and its head")


def _check_views(key: str, g, r: dict) -> None:
    """The views of a result (Д-47): only of a dental-ct run of the orchestrator, each named for that very result."""
    vs = r.get("views", [])
    if not vs:
        return
    if not isinstance(vs, list) or r["module"] != "dental-ct" or "-run-" not in r["path"]:
        raise ManifestError(f"study {key}: only the orchestrator's runs of dental-ct keep files for display")
    n = re.search(r"-run-([0-9]{1,4})\.json$", r["path"]).group(1)
    for v in vs:
        h = VIEW_PATH.fullmatch(v.get("path", "")) if isinstance(v, dict) else None
        if not h or set(v) != {"role", "path", "structure"} or h["study"] != key or h["partner"] != g["partner"] \
                or h["n"] != n or v["role"] not in vocab.VIEW_ROLES \
                or (v["role"] == "report") != (h["structure"] is None) or v["structure"] != h["structure"]:
            raise ManifestError(f"study {key}: a file for display is named views/{key}/[with-<study>/]dental-ct-run-"
                                "<n>-report.html or -surface-<structure>.stl after its result")


def _profile_refusal(read: adapters.Read, profile: str) -> dict | None:
    """The rejection of an accepted result the profile may not hold (brief, section 10), or None."""
    spec = profiles()["profiles"][profile]
    if read.module not in spec["modules"]:
        return {"code": "module_not_in_profile", "codes": [f"profile={profile}"]}
    if spec["models"] == "any_registered" or not read.accepted:
        return None
    allowed = {m["sha256"] for m in spec["models"]}
    contents = read.fields["contents"] or []
    shas = [c.split("=", 1)[1] for c in contents if c.startswith(("model.sha256=", "second_route.model.sha256="))]
    runtimes = [c.split("=", 1)[1] for c in contents if c.startswith("model_versions.runtime=")]
    source = next((c.split("=", 1)[1] for c in contents if c.startswith("provenance.labels_source=")), None)
    if read.module == "dental-seg" and not shas:
        return {"code": "model_not_in_profile", "codes": ["model=not_recorded"]}
    if read.module == "dental-ct" and source in ("model", "edited_after_model") and not shas:
        return {"code": "model_not_in_profile", "codes": ["model=not_recorded"]}
    if any(s not in allowed for s in shas) or any(r != "rules" for r in runtimes):
        return {"code": "model_not_in_profile", "codes": [f"profile={profile}"]}
    return None


def build(manifest: dict, case_dir, profile: str = "personal_research", params=None) -> dict:
    """The case document (version 1) for `manifest`, read from `case_dir`. Raises ManifestError for a manifest
    the builder cannot take and CaseError if the result is not a valid case document (a bug of the builder).
    `params`: the parameters of the checks (`params.load()`, the shipped file, unless a test gives its own)."""
    _check_manifest(manifest, profile)
    params = params or P.load()
    case_dir = Path(case_dir)
    rv = manifest.get("review", {"decisions": [], "journal_head": None})
    not_used = review.withdrawn(rv)        # {sha256: decision id}: results the clinician decided are not used (Д-50)
    nulls: dict[str, dict] = {}
    studies, results, shown = [], [], []
    found: list[tuple[str, dict]] = []
    geometry: dict[str, dict] = {}
    counters: dict[str, int] = {}
    for s in manifest["studies"]:
        key = s["study_key"]
        i_study = len(studies)
        ids = []
        for spec in s.get("results", []):
            module = spec["module"]
            counters[module] = counters.get(module, 0) + 1
            rid = f"{module}:{counters[module]}"
            raw = (case_dir / spec["path"]).read_bytes()
            read = adapters.read_bytes(module, raw)
            refusal = _profile_refusal(read, profile)
            if read.accepted and not refusal and module == "dental-face" \
                    and (read.fields["subject"] or {}).get("pseudonym") != manifest["case_id"]:
                # dental-face registers its scans under the patient's pseudonym (the shared ID table): a result
                # under another one is another patient's, or a mistyped case at its import - never this case's
                # (brief 4.3; the review of phase 4, R4-06). The other pseudonym is not repeated here
                refusal = {"code": "subject_of_another_case", "codes": ["module=dental-face"]}
            if read.accepted and spec.get("run_failed") and not refusal:
                # a file of a run the orchestrator found failed (a fusion run whose other file was refused): kept
                # in sight, never taken - its pair is not in the case (the re-check of 01.12, finding 3)
                refusal = {"code": "run_failed", "codes": ["run_state=failed"]}
            if read.accepted and not refusal and read.sha256 in not_used:
                refusal = {"code": "rejected_by_clinician", "codes": [f"decision={not_used[read.sha256]}"]}
                if module == "dental-face" and read.fields["kind"] == "face_registration":
                    # set aside, a registration is evidence of nothing - and still one its face scans had: setting it
                    # aside confirms no declaration of their calibration (Д-131: stopping never raises a scale).
                    # The surfaces it named are kept for that, by their sha256 alone
                    obs = read.fields["observations"]
                    named = [obs["moving_surface_sha256"]] + (
                        [obs["fixed_sha256"]] if obs["registration_kind"] == "face_to_face" else [])
                    refusal["codes"] += [faces.SET_ASIDE] + [f"{faces.SET_ASIDE_SURFACE}{s}" for s in named]
            if refusal:
                read = adapters.Read(module, read.sha256, False, rejection=refusal)
            i = len(results)
            rec = {"result_id": rid, "study_key": key, "module": module, "path": spec["path"], "sha256": read.sha256,
                   "accepted": read.accepted, "rejection": read.rejection}
            if read.accepted:
                g = adapters.geometry(module, raw)
                if g is not None:
                    geometry[rid] = g
            if read.accepted:
                rec.update(read.fields)
                for name, why in read.nulls.items():
                    nulls[f"/module_results/{i}/" + name.replace(".", "/")] = why
                nulls[f"/module_results/{i}/rejection"] = {"reason": "not_applicable"}
                # its findings (Д-141): the values the lenses ask for, as the module gave them
                found += [(rid, f) for f in read.findings]       # read with the file by its adapter
            else:
                why = "rejected_by_clinician" if read.rejection["code"] == "rejected_by_clinician" \
                    else "result_not_accepted"
                for name in adapters.RESULT_FIELDS:
                    rec[name] = None
                    nulls[f"/module_results/{i}/{name}"] = {"reason": why, "codes": [read.rejection["code"]]}
            # the files for display of a taken result, and of one the clinician decided not to use (its report stays
            # open to reconsider: the review of 01.12, finding 14); of a result refused otherwise, none
            withdrawn = not read.accepted and read.rejection["code"] == "rejected_by_clinician"
            for v in spec.get("views", []) if read.accepted or withdrawn else []:
                # a file for display (Д-47): shown only as dental-ct writes it; one that is not is listed, never shown
                raw_v = (case_dir / v["path"]).read_bytes()
                problem = views.report_problem(raw_v) if v["role"] == "report" else \
                    views.surface_problem(raw_v, v["structure"])
                if v["role"] == "report" and not problem and read.accepted and \
                        read.fields["kind"] in ("cbct_analysis", "cbct_fusion"):
                    rec["module_notices"] = rec["module_notices"] + views.report_sections(raw_v)
                j = len(shown)
                shown.append({"view_id": f"v{j + 1}", "study_key": key, "result_id": rid,
                              "role": v["role"], "path": v["path"], "sha256": hashlib.sha256(raw_v).hexdigest(),
                              "structure": v["structure"],
                              "frame_id": f"study:{key}" if v["role"] == "surface" else None,
                              "accepted": problem is None, "problem": problem})
                if v["role"] == "report":
                    nulls[f"/views/{j}/structure"] = {"reason": "not_applicable"}
                    nulls[f"/views/{j}/frame_id"] = {"reason": "not_applicable"}
                if problem is None:
                    nulls[f"/views/{j}/problem"] = {"reason": "not_applicable"}
            rec["given"] = sorted((dict(x) for x in spec.get("given", [])), key=lambda x: (x["role"], x["sha256"]))
            results.append(rec)
            ids.append(rid)
        modality = s["modality"]
        attachments, face_state = [], None
        scans = [r for r in results[len(results) - len(ids):] if r["accepted"] and r["kind"] == "face_scan"]
        for p in s.get("attachments", []):
            raw_a = (case_dir / p).read_bytes()
            digest = hashlib.sha256(raw_a).hexdigest()
            attachments.append({"path": p, "sha256": digest})
            # a face scan's surface (Д-94): the attachment an accepted face_scan result of the study names by its
            # sha256 - shown only as dental-face wrote it, with exactly the counts that result names
            named = next((r for r in scans if r["observations"]["surface_sha256"] == digest), None)
            if modality == "face_scan" and named is not None:
                problem = views.face_surface_problem(raw_a, named["observations"]["surface_vertices"],
                                                     named["observations"]["surface_triangles"])
                j = len(shown)
                shown.append({"view_id": f"v{j + 1}", "study_key": key, "result_id": named["result_id"],
                              "role": "surface", "path": p, "sha256": digest, "structure": views.FACE_STRUCTURE,
                              "frame_id": f"face:{key}", "accepted": problem is None, "problem": problem})
                if problem is None:
                    nulls[f"/views/{j}/problem"] = {"reason": "not_applicable"}
        if modality == "face_scan":
            face_state = faces.study_state(results, key)     # the accepted result's own (Д-95), never the manifest's
        studies.append({"study_key": key, "modality": modality,
                        "attachment_kind": s.get("attachment_kind") if modality == "attachment" else None,
                        "days_from_anchor": None, "mandible_state": "unknown",
                        "face_scan_state": face_state,
                        "result_ids": ids, "attachments": attachments})
        if modality != "attachment":
            nulls[f"/studies/{i_study}/attachment_kind"] = {"reason": "not_applicable"}
        if modality != "face_scan":
            nulls[f"/studies/{i_study}/face_scan_state"] = {"reason": "not_applicable"}
    clinical = manifest.get("clinical_input") or {}
    keys = {s["study_key"] for s in studies if s["modality"] != "attachment"}
    per_study = {}
    for name in PER_STUDY:        # declared per study (brief 4.4, 4.6, 5.3)
        declared = dict(clinical.get(name) or {})
        for k in declared:
            if k not in keys:
                raise ManifestError(f"{name} names a study the manifest lacks (or an attachment): {k}")
        per_study[name] = {}
        for s in studies:
            if s["modality"] == "attachment":
                continue
            per_study[name][s["study_key"]] = declared.get(s["study_key"])
            if per_study[name][s["study_key"]] is None:
                why = NOT_AWAITED.get(s["modality"], {}).get(name)
                nulls[f"/clinical_input/{name}/{s['study_key']}"] = {"reason": "awaiting_clinician"} \
                    if why is None else \
                    {"reason": why["reason"], "codes": [f"modality={s['modality']}"] + why.get("codes", [])}
    for i_study, s in enumerate(studies):
        # the study's date and mandible state are the clinician's declarations (П-17, П-18): a module's own date is a
        # field of its result, compared with the declaration (capabilities.contradictions), never taken over it
        if s["modality"] == "attachment":      # an attachment's date is not declared in this version
            nulls[f"/studies/{i_study}/days_from_anchor"] = {"reason": "not_implemented_in_this_version",
                                                             "codes": ["attachment_dates"]}
            continue
        day = per_study["days_from_anchor"][s["study_key"]]
        state = per_study["mandible_state"][s["study_key"]]
        s["days_from_anchor"] = None if day is None else day["value"]
        s["mandible_state"] = "unknown" if state is None else state["value"]
        if day is None:
            nulls[f"/studies/{i_study}/days_from_anchor"] = {"reason": "awaiting_clinician"}
    clinical_input = {name: per_study[name] for name in PER_STUDY}
    clinical_input["sex"] = clinical.get("sex")
    if clinical_input["sex"] is None:
        nulls["/clinical_input/sex"] = {"reason": "awaiting_clinician"}
    validation_of, validation = capabilities.validation_entries(results)
    doc = {
        "schema": vocab.SCHEMA, "schema_version": vocab.SCHEMA_VERSION,
        "intended_use": "Research use only - not for clinical decision-making",
        "case_id": manifest["case_id"], "case_version": 1, "previous_version_sha256": None,
        "synthetic": bool(manifest["synthetic"]),
        "studies": studies, "module_results": results, "clinical_input": clinical_input,
        "outputs": [], "contradictions": [],
        "frames": [], "transforms": [], "registrations": [], "face_registrations": [], "cycles": [], "links": [],
        "tooth_map": [],
        "findings": [],
        "views": shown,
        "review": {"decisions": [dict(d, state="not_applicable") for d in rv["decisions"]],   # registration.apply
                   "journal_head": rv["journal_head"]},                                    # derives each state
        "validation": validation,
        "provenance": {"software": {"name": "dental-case", "version": __version__},
                       "profile": profile,
                       "profiles_sha256": adapters.data_sha256("profiles.yaml"),
                       "capabilities_sha256": adapters.data_sha256("capabilities.yaml"),
                       "status_map_sha256": adapters.data_sha256("status_map.yaml"),
                       "validation_records_sha256": adapters.data_sha256("validation_records.yaml"),
                       "glossary_version": capabilities.glossary_version(),
                       "params_sha256": params.sha256},
        "null_reasons": {},
    }
    nulls["/previous_version_sha256"] = {"reason": "not_applicable"}
    for n, (rid, f) in enumerate(found):
        doc["findings"].append({"finding_id": f"f{n + 1}", "result_id": rid,
                                **{k: v for k, v in f.items() if k != "_nulls"}})
        nulls.update({f"/findings/{n}/{k}": v for k, v in f["_nulls"].items()})
    if rv["journal_head"] is None:
        nulls["/review/journal_head"] = {"reason": "not_applicable"}
    for i, d in enumerate(rv["decisions"]):
        if d["note"] is None:
            nulls[f"/review/decisions/{i}/note"] = {"reason": "not_applicable"}
    regs, edges, reg_nulls, edge_nulls = registration.observe(results, geometry)
    doc["registrations"], doc["transforms"] = regs, edges
    for i, n in enumerate(reg_nulls):
        nulls.update({f"/registrations/{i}/{k}": v for k, v in n.items()})
    for i, n in enumerate(edge_nulls):
        nulls.update({f"/transforms/{i}/{k}": v for k, v in n.items()})
    face_regs, face_edges, face_nulls, face_edge_nulls = faces.observe(results, geometry)
    doc["face_registrations"] = face_regs
    doc["transforms"] = edges + face_edges
    for i, n in enumerate(face_nulls):
        nulls.update({f"/face_registrations/{i}/{k}": v for k, v in n.items()})
    for i, n in enumerate(face_edge_nulls, start=len(edges)):
        nulls.update({f"/transforms/{i}/{k}": v for k, v in n.items()})
    doc["contradictions"] = capabilities.contradictions(doc)     # from what was observed, nothing derived
    registration.apply(doc, params)     # then everything derived: a contradiction stops, withholds what it names
    doc["outputs"] = capabilities.assess(doc, validation_of)
    doc["null_reasons"] = dict(sorted(nulls.items()))
    return case.validate(doc, derived=False, params=params)    # its derived parts were derived just above


def _content(doc: dict) -> dict:
    """The document without its version fields: two versions with the same content are the same version."""
    out = {k: v for k, v in doc.items() if k not in ("case_version", "previous_version_sha256", "null_reasons")}
    out["null_reasons"] = {k: v for k, v in doc["null_reasons"].items() if k != "/previous_version_sha256"}
    return out


def _atomic_write(path: Path, data: bytes) -> None:
    """The file appears whole or not at all (a temporary file in the same folder, then a rename)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write(case_dir, doc: dict) -> dict:
    """Store `doc` as the case's current version and return what is stored. If its content equals the current
    version, nothing changes; otherwise the current one is kept as versions/<sha256>.json and `doc` becomes the
    next version, naming it. One writer at a time: a second one waits for it up to WRITE_WAIT seconds, then gets
    `locks.Busy` (a FileExistsError); a writer that was killed leaves no lock behind."""
    case_dir = Path(case_dir)
    with locks.exclusive(case_dir / LOCK, "a write", wait=WRITE_WAIT):
        return _write(case_dir, doc)


# the case document's earlier schemas whose versions a write keeps as they are (a case made with phase 2's code, or
# with the first code of phase 3 - 0.5, before `quality_check` -, or with phase 4's - 0.7, before `findings` -, or
# with lens 1's - 0.8, before a pair of teeth -, or with lens 2's - 0.9, before an entry on the bracket lens -, or with
# lens 3's - 0.10, before an entry on the implant lens and its sites -, or with lens 4's - 0.11, before an entry on the
# prosthodontic lens and dental-ct's restorations -, or with lens 5's - 0.12, before an entry on the endodontic lens and
# dental-ct's root fillings and pulp -, or with lens 6's - 0.13, before an entry on the oral surgery lens and a third
# molar's angle - is made again with this one: its last version stays, unread, under versions/; Д-59, Д-64, Д-141,
# Д-178, Д-197, Д-212, Д-223, Д-236, Д-258)
EARLIER_SCHEMAS = ("dental-case/0.4", "dental-case/0.5", "dental-case/0.6", "dental-case/0.7", "dental-case/0.8",
                   "dental-case/0.9", "dental-case/0.10", "dental-case/0.11", "dental-case/0.12",
                   "dental-case/0.13")


def _stored(current: Path) -> dict:
    """The stored current version: one of this schema, validated as it was derived (`derived=False`), or one of an
    earlier schema, of which only its case and its version number are read."""
    raw = json.loads(current.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and raw.get("schema") in EARLIER_SCHEMAS:
        n = raw.get("case_version")
        if not isinstance(raw.get("case_id"), str) or not isinstance(n, int) or isinstance(n, bool) or n < 1:
            raise case.CaseError(["a stored version of an earlier schema without its case and version number"])
        return raw
    return case.load(current, derived=False)


def _write(case_dir: Path, doc: dict) -> dict:
    current = case_dir / "case.json"
    if current.exists():
        old = _stored(current)
        if old["case_id"] != doc["case_id"]:
            raise case.CaseError(["the folder holds another case"])
        if _content(old) == _content(doc):
            return old
        digest = case.case_sha256(old)
        keep = case_dir / "versions" / f"{digest}.json"
        if keep.exists():
            if hashlib.sha256(keep.read_bytes()).hexdigest() != digest:
                raise RuntimeError("a stored case version differs from its name: refusing to overwrite it")
        else:
            _atomic_write(keep, case.canonical_bytes(old))
        doc = dict(doc)
        doc["case_version"] = old["case_version"] + 1
        doc["previous_version_sha256"] = digest
        doc["null_reasons"] = {k: v for k, v in doc["null_reasons"].items() if k != "/previous_version_sha256"}
    case.validate(doc)
    _atomic_write(current, (json.dumps(doc, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return doc


def changed_inputs(case_dir, doc: dict) -> list[str]:
    """Paths of the case folder whose bytes differ from what this version read (or that are gone)."""
    case_dir = Path(case_dir)
    recorded = [(r["path"], r["sha256"]) for r in doc["module_results"]]
    recorded += [(a["path"], a["sha256"]) for s in doc["studies"] for a in s["attachments"]]
    recorded += [(v["path"], v["sha256"]) for v in doc["views"]]
    changed = []
    for path, digest in dict.fromkeys(recorded):       # a face scan's surface is an attachment and a view: once
        f = case_dir / path
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            changed.append(path)
    return changed


def verify(case_dir, params=None) -> list[str]:
    """Rebuild the case from its manifest and files: [] when the stored current version is exactly that case
    (an edited result, output or declaration in case.json shows here), else what differs; `stale: <file>` for
    each data file that changed since it was built (rebuild it), and `stale: manifest.json` when the folder's
    sources (intake report, declarations, run state) now say something else than the stored manifest. `params`:
    the parameters the case was built with (the shipped file unless a test gives its own)."""
    from . import manifest as mf

    case_dir = Path(case_dir)
    params = params or P.load()
    stored = case.load(case_dir / "case.json", params=params)
    old = case.stale(stored, params)
    if old:
        return [f"stale: {name}" for name in old]
    manifest = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
    if mf.report(case_dir) is not None and mf.compose(case_dir) != manifest:
        return ["stale: manifest.json"]
    fresh = build(manifest, case_dir, profile=stored["provenance"]["profile"], params=params)
    a, b = _content(stored), _content(fresh)
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
