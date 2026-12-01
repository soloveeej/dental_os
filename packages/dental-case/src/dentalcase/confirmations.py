"""The confirmation queue (brief 5.8; PLT-REV-01; decision Д-49): everything the case waits for from the clinician, in
one list, derived from the case document alone. (Named `confirmations`, not `queue`: the standard library's `queue`
must never be shadowed.)

Each item names who waits (`owner`: a module, or the platform), the study and the result, what (`what`, a glossary
term `queue_<what>`), why - the codes as the module or the case writes them, verbatim - and how it is done:

- a module's own confirmation is done by the module's own tool (`tool`: its command or its API call, as the module
  documents it; or `none` with the reason, a glossary term, where the module has no tool). The platform never writes
  a module's file: the module's tool does, and the orchestrator reads the module's result again as it is.
- the platform's own: a declaration missing (`declare`), the identity or the side of a pair whose merge waits for the
  clinician, a contradiction nobody has resolved - decided in the platform's review layer (`review.py`, `decision`:
  the kind and subject it takes; a contradiction by not using one of its sources, or by correcting a declaration).

What waits for the user's decision per installation, not per case (dental-ct's thresholds, its «Вимкнені перевірки»),
is `installation_items` - listed apart, and not counted as a request of the case: the requests per case are a measured
number (brief 5.8: needless requests teach to accept without looking).

Where each item comes from (the modules' own fields, read by the adapters; step 0a, section 1; docs/phase3.md,
section 0):

| module | waits for | from | tool |
| --- | --- | --- | --- |
| dental-seg | the labels reviewed by a person | `meta.status` auto / draft | none: the status says who made the labels (`dentalseg import-v1 --status`) |
| dental-ct | the orientation of a volume | `qa.orientation.status` unconfirmed | `dentalct confirm-orientation` |
| dental-ct | the review and signature of its report | `review.status` auto_unreviewed | none (R-REV-09, R-REV-12) |
| dental-ceph | the landmarks confirmed | `review.status` not confirmed | `dentalceph annotator`, then `dentalceph measure` |
| dental-ceph | the profile side | `orientation.profile_side_check` not consistent | `dentalceph annotator`, then `dentalceph measure` |
| dental-tmj-mri | a decision on each item | `review.status` pending | `tmjmri review-page`, then `tmjmri review-apply` |
| dental-tmj-mri | each joint's side | `joints[].laterality_confirmed` not true | `tmjmri review-page`, then `tmjmri review-apply` |
| dental-photo | the review of the result | `doctor_review.status` pending / in_review | `POST /v1/analyses/{analysis_id}/review` |
| dental-photo | a view the model or the assistant named | `images[].view_source` | `PATCH /v1/images/{image_id}` |
| dental-photo | a parity not determined | `images[].parity` | `PATCH /v1/images/{image_id}` |
"""
from __future__ import annotations

import re

from . import registration

MODULE_TOOLS = {
    "seg_labels_not_reviewed": ("none", "no_review_tool"),
    "ct_orientation_unconfirmed": ("command", "dentalct confirm-orientation"),
    "ct_report_not_signed": ("none", "no_signing_tool"),
    "ceph_landmarks_not_confirmed": ("command", "dentalceph annotator; dentalceph measure"),
    "ceph_profile_side": ("command", "dentalceph annotator; dentalceph measure"),
    "mri_review_pending": ("command", "tmjmri review-page; tmjmri review-apply"),
    "mri_joint_side": ("command", "tmjmri review-page; tmjmri review-apply"),
    "photo_review_pending": ("api", "POST /v1/analyses/{analysis_id}/review"),
    "photo_view_unconfirmed": ("api", "PATCH /v1/images/{image_id}"),
    "photo_parity_undetermined": ("api", "PATCH /v1/images/{image_id}"),
}
PLATFORM_WHAT = ("declaration_missing", "pair_identity", "pair_cause", "pair_side", "contradiction")
WHAT = tuple(MODULE_TOOLS) + PLATFORM_WHAT
INSTALLATION_WHAT = ("ct_thresholds_not_approved",)
_VIEW_SOURCE = re.compile(r"images\.(?P<view>[A-Za-z0-9_.:-]+)\.view_source=(?P<source>[a-z_]+)")
_JOINT_SIDE = re.compile(r"joints\.(?P<side>[A-Za-z]+)\.laterality_confirmed=(?P<value>[a-z]+)")


def _item(owner, what, *, study_key, result_id=None, codes=(), detail=None, tool=None, decision=None,
          evidence=()) -> dict:
    kind, text = tool or ("platform", "review" if decision else "declare")
    return {"item_id": ":".join(x for x in (owner, what, study_key or "case", result_id or "", detail or "") if x),
            "owner": owner, "what": what, "study_key": study_key, "result_id": result_id, "codes": list(codes),
            "detail": detail, "tool": {"kind": kind, "text": text}, "decision": decision,
            "evidence": sorted(set(evidence))}


def _module_items(r: dict, views_of: dict) -> list[dict]:
    blocks = r["module_blocks"] or []
    status = r["source_review_status"]
    ev = [r["result_id"]] + views_of.get(r["result_id"], [])
    out = []

    def add(what, codes, detail=None):
        out.append(_item(r["module"], what, study_key=r["study_key"], result_id=r["result_id"], codes=codes,
                         detail=detail, tool=MODULE_TOOLS[what], evidence=ev))

    kind = r["kind"]
    if kind == "scan_segmentation" and status in ("auto", "draft"):
        add("seg_labels_not_reviewed", [f"meta.status={status}"])
    elif kind == "cbct_analysis":
        unconfirmed = [b for b in blocks if b == "qa.orientation.status=unconfirmed"]
        if unconfirmed:
            add("ct_orientation_unconfirmed", unconfirmed)
        if status == "auto_unreviewed":
            add("ct_report_not_signed", [f"review.status={status}"])
    elif kind == "ceph_analysis":
        if status != "confirmed":
            add("ceph_landmarks_not_confirmed", [f"review.status={status}"])
        side = [b for b in blocks if b.startswith("orientation.profile_side_check=")]
        if side:
            add("ceph_profile_side", side)
    elif kind == "tmj_findings":
        if status == "pending":
            add("mri_review_pending", [f"review.status={status}"])
        for b in blocks:
            m = _JOINT_SIDE.fullmatch(b)
            if m and m["value"] != "true":
                add("mri_joint_side", [b], detail=m["side"])
    elif kind == "photo_analysis":
        if status in ("pending", "in_review"):
            add("photo_review_pending", [f"doctor_review.status={status}"])
        for b in blocks:
            m = _VIEW_SOURCE.fullmatch(b)
            if m and m["source"] != "doctor":
                add("photo_view_unconfirmed", [b], detail=m["view"])
        parity = [c for c in (r["laterality"] or {}).get("source_status", [])
                  if c in ("images.parity=undetermined", "images.parity=null")]
        if parity:
            add("photo_parity_undetermined", sorted(set(parity)))
    return out


def items(doc: dict) -> list[dict]:
    """The queue of the case: the modules' items (in the order of the results), then the platform's - the
    declarations missing, the pairs whose merge waits for the clinician, the unresolved contradictions."""
    views_of: dict = {}
    for v in doc["views"]:
        if v["accepted"] and v["role"] == "report":
            views_of.setdefault(v["result_id"], []).append(v["view_id"])
    out = []
    for r in doc["module_results"]:
        if r["accepted"]:
            out += _module_items(r, views_of)
    # the clinician's declarations the case shows as awaited (their null reason)
    for pointer, why in doc["null_reasons"].items():
        m = re.fullmatch(r"/clinical_input/(?P<name>[a-z_]+)(?:/(?P<study>[a-z][a-z0-9_-]{0,63}))?", pointer)
        if m and why["reason"] == "awaiting_clinician":
            out.append(_item("platform", "declaration_missing", study_key=m["study"], detail=m["name"],
                             codes=[f"clinical_input.{m['name']}" + (f".{m['study']}" if m["study"] else "") + "=null"]))
    # a pair whose link waits for the clinician: its identity not assessed, its side not cross-checked - asked only
    # where a decision can lift the wait (not on a pair stopped by its inconsistency or a side conflict); a pair the
    # platform found inconsistent asks for its cause (brief 4.3: the clinician names it, the platform never does)
    applied = {(d["kind"], tuple(sorted(d["subject"].items()))) for d in doc["review"]["decisions"]
               if d["state"] == "applied"}
    for link in doc["links"]:
        if not link["link_id"].startswith("scan:") or "placed_as_in" not in link:
            continue
        cbct = link["placed_as_in"]["study_key"]
        regs = [g for g in doc["registrations"] if g["scan_study"] == link["study_key"] and g["jaw"] == link["jaw"]
                and g["cbct_study"] == cbct]
        if not regs:
            continue
        subject = {"scan_study": link["study_key"], "jaw": link["jaw"], "cbct_study": cbct}
        ev = [g["result_id"] for g in regs] + [k for g in regs for k in g["pairing"].values() if k]
        ev += [v for g in regs for v in views_of.get(g["result_id"], [])]
        ev += [v for g in regs if g["pairing"]["cbct_result"] for v in views_of.get(g["pairing"]["cbct_result"], [])]
        detail = f"{link['jaw']}:{cbct}"
        identity_checks = [ch for g in regs for ch in g["checks"] if ch["check"] == "identity"]
        if any(ch["state"] == "failed" for ch in identity_checks) and \
                ("pair_identity", tuple(sorted(subject.items()))) not in applied:
            out.append(_item("platform", "pair_cause", study_key=link["study_key"], detail=detail,
                             codes=sorted({c for ch in identity_checks if ch["state"] == "failed" for c in ch["codes"]}),
                             decision={"kind": "pair_identity", "subject": subject}, evidence=ev))
        stops = set(link["reasons"])
        if "awaiting_clinician" not in stops or stops & {"pair_inconsistent", "laterality_conflict"}:
            continue
        if any(g["identity"] == "not_assessed" for g in regs):
            codes = sorted({c for ch in identity_checks for c in ch["codes"]})
            out.append(_item("platform", "pair_identity", study_key=link["study_key"], detail=detail, codes=codes,
                             decision={"kind": "pair_identity", "subject": subject}, evidence=ev))
        if any(g["side"] == "laterality_not_cross_checked" for g in regs):
            codes = sorted({c for g in regs for c in registration.side_state(g["checks"])[1]}
                           | {c for g in regs for ch in g["checks"] if ch["check"] in ("cbct_side", "mirror_excluded")
                              and ch["state"] != "passed" for c in ch["codes"]})
            out.append(_item("platform", "pair_side", study_key=link["study_key"], detail=detail, codes=codes,
                             decision={"kind": "pair_side", "subject": subject}, evidence=ev))
    res = {r["result_id"]: r for r in doc["module_results"]}
    for c in doc["contradictions"]:
        if c["resolved"]:
            continue
        sources = [s for s in c["sources"] if s != "clinical_input"]
        out.append(_item("platform", "contradiction", study_key=res[sources[0]]["study_key"] if sources else None,
                         detail=c["contradiction_id"], codes=[f"topic={c['topic']}", f"withholds={c['withholds']}"]
                         + c["codes"], evidence=sources,
                         decision={"kind": "result_use", "subjects": [{"result_sha256": res[s]["sha256"]}
                                                                      for s in sources],
                                   "declaration": "clinical_input" in c["sources"]}))
    return out


def installation_items(doc: dict) -> list[dict]:
    """What waits for the user's decision per installation, as the case's module files show it (not counted as the
    case's requests): dental-ct's checks whose thresholds are not approved («Вимкнені перевірки», its report)."""
    out = []
    for r in doc["module_results"]:
        if r["accepted"] and r["kind"] == "cbct_analysis" and any(
                n["source"] == "report#disabled" for n in r["module_notices"] or []):
            out.append(_item("installation", "ct_thresholds_not_approved", study_key=r["study_key"],
                             result_id=r["result_id"], tool=("none", "user_decision"), evidence=[r["result_id"]]))
    return out


def count(doc: dict) -> int:
    """The requests of the case to the clinician (brief 5.8: a measured number)."""
    return len(items(doc))
