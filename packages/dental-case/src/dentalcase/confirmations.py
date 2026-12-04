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
| dental-seg | the labels reviewed by a clinician | `meta.status` auto / draft / labeled (`docs/conventions.md` §7: `labeled` is a technician's, `reviewed` a clinician's) | its labeler (`tools/labeler.html`, status «перевірено лікарем»), then `dentalseg import-v1`; the new document comes in by the intake |
| dental-ct | the orientation of a volume | `qa.orientation.status` unconfirmed | `dentalct confirm-orientation` |
| dental-ct | the review and signature of its report | `review.status` auto_unreviewed | none (R-REV-09, R-REV-12) |
| dental-ceph | the landmarks confirmed | `review.status` not confirmed | `dentalceph annotator`, then `dentalceph measure` |
| dental-ceph | the profile side | `orientation.profile_side_check` not consistent | `dentalceph annotator`, then `dentalceph measure` |
| dental-tmj-mri | a decision on each item | `review.status` pending | `tmjmri review-page`, then `tmjmri review-apply` |
| dental-tmj-mri | each joint's side | `joints[].laterality_confirmed` not true | `tmjmri review-page`, then `tmjmri review-apply` |
| dental-photo | the review of the result | `doctor_review.status` pending / in_review | `POST /v1/analyses/{analysis_id}/review` |
| dental-photo | a view the model or the assistant named | `images[].view_source` | `POST /v1/analyses/{analysis_id}/review` (an override: once an analysis exists, `PATCH /v1/images/{image_id}` answers 409 `USE_REVIEW`, `api/openapi.yaml`) |
| dental-photo | a parity not determined | `images[].parity` | `POST /v1/analyses/{analysis_id}/review` (the same) |

| dental-face | a retractor scan not registered with the upper jaw's scan of the case | no `face_registration` of it with a scan | `dentalface register-teeth` (the person picks the pairs) |
| dental-face | a scan of another state not registered with a face scan of the case | no `face_registration` of it with a face scan | `dentalface register-states` (the person marks the region) |

A face scan's pair (phase 4) is asked as a scan's is - its cause when the platform found it inconsistent, its identity
and its side where a decision lifts the wait - and only where that places the scan: its other end is placed already
and the scan itself is not (a pair behind a scan whose own jaw waits is asked once that jaw is placed). A face scan
whose scale is not verified is no request: it is shown so («масштаб не перевірено») and stays for display only.

Not asked (decision Д-68): dental-ct's proposal to renumber CBCT teeth by a scan (`numbering_proposal.changes`, its
`--confirm-renumbering`, R-FUS-01). The brief keeps renumbering by a scan off (5.3) and makes a difference of numbers a
contradiction (5.2, 5.6): the case's `tooth_numbering` contradiction is the item, and an analysis renumbered from a
scan is refused (`adapters.py`). The proposal's changes are in the fusion's codes.
"""
from __future__ import annotations

import json
import re

from . import faces, registration, review

MODULE_TOOLS = {
    "seg_labels_not_reviewed": ("tools", "dental-seg tools/labeler.html; dentalseg import-v1"),
    "ct_orientation_unconfirmed": ("command", "dentalct confirm-orientation"),
    "ct_report_not_signed": ("none", "no_signing_tool"),
    "ceph_landmarks_not_confirmed": ("command", "dentalceph annotator; dentalceph measure"),
    "ceph_profile_side": ("command", "dentalceph annotator; dentalceph measure"),
    "mri_review_pending": ("command", "tmjmri review-page; tmjmri review-apply"),
    "mri_joint_side": ("command", "tmjmri review-page; tmjmri review-apply"),
    "photo_review_pending": ("api", "POST /v1/analyses/{analysis_id}/review"),
    "photo_view_unconfirmed": ("api", "POST /v1/analyses/{analysis_id}/review"),
    "photo_parity_undetermined": ("api", "POST /v1/analyses/{analysis_id}/review"),
    "face_teeth_registration_missing": ("command", "dentalface register-teeth"),
    "face_states_registration_missing": ("command", "dentalface register-states"),
}
PLATFORM_WHAT = ("declaration_missing", "pair_identity", "pair_cause", "pair_side", "decision_stale", "contradiction",
                 "face_pair_identity", "face_pair_cause", "face_pair_side")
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
    if kind == "scan_segmentation" and status in ("auto", "draft", "labeled"):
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
    # every pair the platform found inconsistent asks for its cause, wherever its link is (a jaw dental-ct could not
    # register too: brief 4.3, the clinician names the cause, the platform never does); a pair whose link waits for
    # the clinician - its identity not assessed, its side not cross-checked - is asked for a confirmation only on its
    # placed link, and only where a decision can lift the wait (not on a pair stopped by its inconsistency or a side
    # conflict: Д-57)
    applied = {(d["kind"], tuple(sorted(d["subject"].items()))) for d in doc["review"]["decisions"]
               if d["state"] == "applied"}
    links = {x["link_id"]: x for x in doc["links"]}
    pairs: dict = {}
    for g in doc["registrations"]:
        pairs.setdefault((g["scan_study"], g["jaw"], g["cbct_study"]), []).append(g)
    for (scan, jaw, cbct), regs in pairs.items():
        subject = {"scan_study": scan, "jaw": jaw, "cbct_study": cbct}
        ev = [g["result_id"] for g in regs] + [k for g in regs for k in g["pairing"].values() if k]
        ev += [v for g in regs for v in views_of.get(g["result_id"], [])]
        ev += [v for g in regs if g["pairing"]["cbct_result"] for v in views_of.get(g["pairing"]["cbct_result"], [])]
        detail = f"{jaw}:{cbct}"
        identity_checks = [ch for g in regs for ch in g["checks"] if ch["check"] == "identity"]
        if any(ch["state"] == "failed" for ch in identity_checks) and \
                ("pair_identity", tuple(sorted(subject.items()))) not in applied:
            out.append(_item("platform", "pair_cause", study_key=scan, detail=detail,
                             codes=sorted({c for ch in identity_checks if ch["state"] == "failed" for c in ch["codes"]}),
                             decision={"kind": "pair_identity", "subject": subject}, evidence=ev))
        link = links.get(f"scan:{scan}:{jaw}")
        if link is None or (link.get("placed_as_in") or {}).get("study_key") != cbct:
            continue
        stops = set(link["reasons"])
        if "awaiting_clinician" not in stops or stops & {"pair_inconsistent", "laterality_conflict"}:
            continue
        if any(g["identity"] == "not_assessed" for g in regs):
            codes = sorted({c for ch in identity_checks for c in ch["codes"]})
            out.append(_item("platform", "pair_identity", study_key=scan, detail=detail, codes=codes,
                             decision={"kind": "pair_identity", "subject": subject}, evidence=ev))
        if any(g["side"] == "laterality_not_cross_checked" for g in regs):
            codes = sorted({c for g in regs for c in registration.side_state(g["checks"])[1]}
                           | {c for g in regs for ch in g["checks"] if ch["check"] in ("cbct_side", "mirror_excluded")
                              and ch["state"] != "passed" for c in ch["codes"]})
            out.append(_item("platform", "pair_side", study_key=scan, detail=detail, codes=codes,
                             decision={"kind": "pair_side", "subject": subject}, evidence=ev))
    out += _face_items(doc, applied, links)
    # a stop whose results changed still stops (Д-69): the clinician looks again - revokes it or decides anew; a
    # cause the queue asks anew already is not asked twice
    asked_cause = {json.dumps(i["decision"]["subject"], sort_keys=True) for i in out
                   if i["what"] in ("pair_cause", "face_pair_cause")}
    for d in doc["review"]["decisions"]:
        if d["state"] != "stale" or d["answer"] not in review.STOPS:
            continue
        s_ = d["subject"]
        if d["kind"] == "pair_identity" and json.dumps(s_, sort_keys=True) in asked_cause:
            continue
        regs = review.pair_registrations(doc, s_)
        ev = [g["result_id"] for g in regs] + [k for g in regs for k in g["pairing"].values() if k]
        face = review.is_face_pair(s_)
        item = _item("platform", "decision_stale", study_key=s_["face_study"] if face else s_["scan_study"],
                     detail=f"{s_['with_study']}:{d['kind']}" if face else
                     f"{s_['jaw']}:{s_['cbct_study']}:{d['kind']}",      # a pair may hold both kinds' stops
                     codes=[f"decision={d['decision_id']}", f"answer={d['answer']}"],
                     decision={"kind": d["kind"], "subject": s_}, evidence=ev)
        # the answers the layer takes on it now: revoke it, or decide anew what the case asks (review.asked)
        item["answers"] = [a for a in review.KINDS[d["kind"]] if a == "revoked" or review.asked(doc, d["kind"], s_, a)]
        out.append(item)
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


def _face_items(doc: dict, applied: set, links: dict) -> list[dict]:
    """The face scans' requests (phase 4): the module's own - a registration nobody made yet, with dental-face's
    command - then the platform's, pair by pair, as a scan's."""
    out = []
    frames = {f["frame_id"]: f for f in doc["frames"]}
    # a registration that did not hold is no registration, and neither is one a failed check of its own stops (its
    # region, its state, its fit: Д-133) - nothing anybody answers places a scan by it: dental-face is asked again
    held = [g for g in doc["face_registrations"] if g["module_values"]["registered"]]
    sound = [g for g in held if not faces.check_stops(g["checks"])]
    upper_scans = sorted(f["study_key"] for f in doc["frames"] if f["kind"] == "scan" and f.get("jaw") == "upper"
                         and f["state"] == "defined")
    face_studies = [s for s in doc["studies"] if s["modality"] == "face_scan"
                    and frames.get(f"face:{s['study_key']}", {}).get("state") == "defined"]
    retractors = [s["study_key"] for s in face_studies if s["face_scan_state"] == "retractor"]

    ended = {pair for pair, kinds in review.pair_decisions(doc).items()
             if any(d["answer"] in review.STOPS for d in kinds.values())}

    def attempts(key: str, kind: str) -> tuple[list[str], list[str]]:
        """(codes, result ids) of the registrations of this scan that did not hold: what dental-face said of each -
        its reason, and its verdict where a mirrored copy fitted while the file as given lay nowhere near. Such an
        attempt weighs nothing on a pair (it placed nothing: R4-10) and is no contradiction of its own, but the
        person asked to register again sees the module's words: a file that keeps failing may be a mirror image."""
        codes, ids = [], []
        for g in doc["face_registrations"]:
            mv = g["module_values"]
            if g["kind"] != kind or key not in (g["face_study"], g["with_study"]):
                continue
            if mv["registered"]:                # it held, and a check of its own stops it: named with that check
                stops = faces.check_stops(g["checks"])
                if stops:
                    ids.append(g["result_id"])
                    codes += [f"registration={g['face_registration_id']}:{stop}" for stop in stops]
                continue
            ids.append(g["result_id"])
            codes.append(f"attempt={g['face_registration_id']}:reason={mv['reason']}")
            if mv["mirror"]["verdict"] == "mirrored_copy_fits_better":
                codes.append(f"attempt={g['face_registration_id']}:mirror=mirrored_copy_fits_better")
        return codes, ids

    for s in face_studies:
        key, state = s["study_key"], s["face_scan_state"]
        ev = sorted(r["result_id"] for r in faces.face_scans(doc["module_results"]) if r["study_key"] == key)
        # a study the clinician stopped this scan's pair with (a cause named, a side that disagrees) is not offered
        # to register it with again (the re-check of phase 4: «another patient's» was said, and the queue went on
        # asking for the same two files)
        scans = [k for k in upper_scans if ("face", key, k) not in ended]
        if state == "retractor" and scans and not any(g["kind"] == "face_to_scan" and g["face_study"] == key
                                                      for g in sound):
            tried, tried_ids = attempts(key, "face_to_scan")
            out.append(_item("dental-face", "face_teeth_registration_missing", study_key=key,
                             codes=[f"scan={k}" for k in scans] + tried,
                             tool=MODULE_TOOLS["face_teeth_registration_missing"], evidence=ev + tried_ids))
        others = [k for k in retractors if k != key and ("face", *sorted((key, k))) not in ended]
        # a scan of another state reaches the teeth through a retractor scan: asked while it is tied to no face scan
        # either way
        tied = any(g["kind"] == "face_to_face" and key in (g["face_study"], g["with_study"]) for g in sound)
        if state in ("rest", "smile") and others and not tied:
            tried, tried_ids = attempts(key, "face_to_face")
            out.append(_item("dental-face", "face_states_registration_missing", study_key=key,
                             codes=[f"face_scan={k}" for k in others] + tried,
                             tool=MODULE_TOOLS["face_states_registration_missing"], evidence=ev + tried_ids))
    # a pair is its registrations that held: one that did not register is no evidence either way (it is asked for
    # again above, and weighs nothing on a pair another registration places - R4-10)
    pairs: dict = {}
    for g in held:
        if g["with_study"] is not None:         # of two face scans the pair is the two studies, either way round
            pairs.setdefault(faces.pair_studies(g), []).append(g)
    for (face_study, with_study), regs in pairs.items():
        subject = {"face_study": face_study, "with_study": with_study}
        ev = [g["result_id"] for g in regs] + [k for g in regs for k in g["pairing"].values() if k]
        ev += [v["view_id"] for v in doc["views"] if v["accepted"] and v["role"] == "surface"
               and v["study_key"] in (face_study, with_study) and v["structure"] == "face"]
        identity_checks = [ch for g in regs for ch in g["checks"] if ch["check"] == "face_identity"]
        if any(ch["state"] == "failed" for ch in identity_checks) and \
                ("pair_identity", tuple(sorted(subject.items()))) not in applied:
            out.append(_item("platform", "face_pair_cause", study_key=face_study, detail=with_study,
                             codes=sorted({c for ch in identity_checks if ch["state"] == "failed" for c in ch["codes"]}),
                             decision={"kind": "pair_identity", "subject": subject}, evidence=ev))
        # a confirmation is asked where it places a scan: the pair has an edge, nothing stops it for good, its other
        # end is placed and the scan itself is not (Д-57; a pair behind a jaw that waits is asked once the jaw is in).
        # A pair that a failed check of its own stops is stopped whatever is answered: nothing is asked on it (R4-09;
        # Д-133)
        stopped = any(faces.stopped(doc, g, g["identity"], g["side"]) for g in regs) \
            or any(faces.check_stops(g["checks"]) for g in regs)
        placed = {k: bool((links.get(k) or {}).get("path")) for k in (
            f"face:{face_study}", f"face:{with_study}", f"scan:{with_study}:upper")}
        here = placed[f"face:{face_study}"]
        if regs[0]["kind"] == "face_to_scan":       # the scan's own jaw is placed, the face scan not yet
            wanted = placed[f"scan:{with_study}:upper"] and not here
        else:                                       # one of the two face scans is placed: the pair places the other
            wanted = here != placed[f"face:{with_study}"]
        if stopped or not any(g["transform_id"] for g in regs) or not wanted:
            continue
        if any(g["identity"] == "not_assessed" for g in regs):
            out.append(_item("platform", "face_pair_identity", study_key=face_study, detail=with_study,
                             codes=sorted({c for ch in identity_checks for c in ch["codes"]}),
                             decision={"kind": "pair_identity", "subject": subject}, evidence=ev))
        if any(g["side"] == "laterality_not_cross_checked" for g in regs):
            codes = sorted({c for g in regs for ch in g["checks"] if ch["check"] == "face_mirror"
                            and ch["state"] != "passed" for c in ch["codes"]}
                           | {m for g in regs for m in g["marks"]})
            out.append(_item("platform", "face_pair_side", study_key=face_study, detail=with_study, codes=codes,
                             decision={"kind": "pair_side", "subject": subject}, evidence=ev))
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
