"""Applying the clinician's review (stage R, part 2; ADR-0022).

The review page (review_page.py) is built from one findings document and saves what the
clinician did there as events (`tmj_review`). This module derives the review from them — the
last decision on an item wins — and writes it into the findings, together with a local audit
log in which every entry names the SHA-256 of the entry before it, so a changed or removed
entry breaks the chain.

Checks before anything is written: the review file and the findings match their schemas and
each other (the digest of the findings the page was built from, the study); the events are in
order, name joints and items the clinician can decide on, carry the comment of every
rejection and no comment that looks like patient data; the audit log is intact and ends with
these very findings (or is new, for findings never reviewed). Then everything is prepared —
the reviewed findings, the planner flags, the report pages (none for a rejected analysis) — the
log is appended, and the files are written. A check that fails writes nothing.
"""

from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .document import (LATERALITY, REVIEW_ITEMS, _said, findings_digest, review_errors, reviewable_items)
from .glossary import Glossary, load_glossary
from .review_page import REVIEW_PAGE_FILES, build_review_page, looks_like_patient_data

AUDIT_LOG = "audit-log.jsonl"
LOG_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
GENESIS = "0" * 64
SIDE_REASON = "laterality_not_confirmed"     # the joint's review reason while its side is not confirmed


class ReviewInvalid(ValueError):
    """The review file or the findings are malformed or contradict themselves (exit 1)."""


class ReviewRefused(RuntimeError):
    """The review does not belong to these findings, or the audit log does not (exit 5)."""


def canonical(doc: Any) -> str:
    return json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha(text: str | bytes) -> str:
    return hashlib.sha256(text.encode("utf-8") if isinstance(text, str) else text).hexdigest()


def result_digest(findings: dict[str, Any]) -> str:
    """The digest of reviewed findings without their audit reference (which names the log entry
    that holds this digest)."""
    doc = copy.deepcopy(findings)
    doc["review"].pop("audit", None)
    return findings_digest(doc)


# ---------------------------------------------------------------------------------- audit log

@dataclass
class AuditLog:
    path: Path
    lines: list[str] = field(default_factory=list)
    entries: list[dict[str, Any]] = field(default_factory=list)

    @property
    def head(self) -> str:
        return _sha(self.lines[-1]) if self.lines else GENESIS


def read_audit_log(path: str | Path) -> AuditLog:
    """The log with its chain verified: entry n has seq n and the SHA-256 of entry n-1 (zeros
    for the first), each line as written (canonical JSON). A missing file is an empty log."""
    p = Path(path)
    if not p.exists():
        return AuditLog(p)
    raw = p.read_text(encoding="utf-8")
    if raw and not raw.endswith("\n"):
        raise ReviewRefused(f"audit log {p.name}: the last entry is incomplete")
    lines = raw.split("\n")[:-1] if raw else []
    entries, prev = [], GENESIS
    for i, line in enumerate(lines, 1):
        try:
            entry = json.loads(line)
        except ValueError:
            raise ReviewRefused(f"audit log {p.name}: entry {i} is not JSON") from None
        if not isinstance(entry, dict) or canonical(entry) != line:
            raise ReviewRefused(f"audit log {p.name}: entry {i} is not as it was written")
        if entry.get("seq") != i or entry.get("prev_sha256") != prev:
            raise ReviewRefused(f"audit log {p.name}: the chain breaks at entry {i}")
        entries.append(entry)
        prev = _sha(line)
    return AuditLog(p, lines, entries)


def check_audit(findings: dict[str, Any], log: AuditLog) -> None:
    """The log must end with these findings: its last entry applied a review whose result they
    are, unchanged since (their report text aside), and its head is the one they name. Findings
    never reviewed need a log that holds nothing yet."""
    audit = findings["review"].get("audit")
    if audit is None:
        if log.lines:
            raise ReviewRefused(f"audit log {log.path.name} already holds a review history, and these findings "
                                f"name none: apply the review to the findings that log ends with, or use another log")
        unlogged = unlogged_review(findings)
        if unlogged:
            raise ReviewRefused("the findings name no audit log but already hold review decisions ("
                                + ", ".join(unlogged) + "): only review-apply records a decision")
        return
    if not log.lines:
        raise ReviewRefused(f"the findings name audit log {audit['log']} ending with {audit['head_sha256'][:12]}…, "
                            f"but {log.path.name} is missing or empty (give its place with --log)")
    if log.head != audit["head_sha256"]:
        raise ReviewRefused(f"audit log {log.path.name} does not end where the findings say "
                            f"({log.head[:12]}… ≠ {audit['head_sha256'][:12]}…)")
    last = log.entries[-1]["event"]
    if last.get("type") != "applied" or last.get("result_findings_sha256") != result_digest(findings):
        raise ReviewRefused("the findings were changed after the last review was applied to them")


def unlogged_review(findings: dict[str, Any]) -> list[str]:
    """What findings that name no audit log say about a review (independent review of
    2026-11-18, C-03): such findings were never reviewed, so they hold no decision, reviewer,
    comment, edit or confirmed side, and their status is pending - else the decisions were
    written by hand and no log holds them."""
    review = findings["review"]
    said = []
    if review.get("status") != "pending":
        said.append(f"status {review.get('status')}")
    if review.get("items"):
        said.append(f"{len(review['items'])} decisions")
    for key in ("reviewer", "comment", "reviewed_at"):
        if isinstance(review.get(key), str) and review[key].strip():
            said.append(key)
    if review.get("edits"):
        said.append("edits")
    said += [f"side {j['side']} confirmed" for j in findings["joints"] if j.get("laterality_confirmed")]
    return said


def check_review_evidence(findings: dict[str, Any], log_path: str | Path) -> None:
    """Before a report or a review page shows a review (C-02): findings never reviewed must hold
    none (``unlogged_review``); reviewed findings must be the result the audit log ends with
    (``verify_review``) - a final report rests on the logged decisions, never on fields alone."""
    if findings["review"].get("audit") is None:
        unlogged = unlogged_review(findings)
        if unlogged:
            raise ReviewRefused("the findings name no audit log but hold review decisions (" + ", ".join(unlogged)
                                + "): only review-apply records a decision")
        return
    verify_review(findings, log_path)


def verify_review(findings: dict[str, Any], log_path: str | Path) -> str:
    """Check that the audit log is intact and ends with these reviewed findings; its head."""
    if findings["review"].get("audit") is None:
        raise ReviewRefused("the findings name no audit log: no review was applied to them")
    log = read_audit_log(log_path)
    check_audit(findings, log)
    return log.head


# ---------------------------------------------------------------------------------- the review

def _time(seq: int, value: str) -> str:
    try:
        t = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ReviewInvalid(f"event {seq}: 'at' is not a date and time") from None
    if t.tzinfo is None:
        raise ReviewInvalid(f"event {seq}: 'at' has no time zone")
    return value


def _set_side(joint: dict[str, Any], confirmed: bool) -> None:
    """The side flag follows the clinician's decision; so does the review reason that says the
    side is not confirmed (and with it needs_review, which is true while any reason remains)."""
    joint["laterality_confirmed"] = confirmed
    reasons = set(joint["review_reasons"])
    if confirmed:
        reasons.discard(SIDE_REASON)
    else:
        reasons.add(SIDE_REASON)
    joint["review_reasons"] = sorted(reasons)
    joint["needs_review"] = bool(reasons)


def derive_review(findings: dict[str, Any], review_doc: dict[str, Any]) -> dict[str, Any]:
    """The findings with the review the events give, starting from the review they hold."""
    events = review_doc["events"]
    if [e["seq"] for e in events] != list(range(1, len(events) + 1)):
        raise ReviewInvalid("the events must be numbered 1, 2, 3, … in the order they happened")
    joints = {j["side"]: j for j in findings["joints"]}
    review = findings["review"]
    decisions = {(d["joint"], d["item"]): {"decision": d["decision"], "comment": d["comment"]}
                 for d in review["items"]}
    reviewer = review["reviewer"]
    reviewed_at = review.get("reviewed_at")
    analysis_rejected = review["status"] == "rejected" and _said(review.get("comment"))
    comment = review.get("comment") if analysis_rejected else None
    for e in events:
        seq, kind = e["seq"], e["type"]
        _time(seq, e["at"])
        text = (e.get("comment") or "").strip() or None
        if looks_like_patient_data(text):
            raise ReviewInvalid(f"event {seq}: the comment looks like patient data (a date, a long number or an "
                                f"e-mail address); the audit log must not hold it")
        if "name" in e and kind != "reviewer":
            # a name belongs to the reviewer event only: on any other it went verbatim into the log
            # (independent review of 2026-11-18, C-16)
            raise ReviewInvalid(f"event {seq}: only a reviewer event carries a name")
        if kind == "reviewer" and looks_like_patient_data(e.get("name")):
            raise ReviewInvalid(f"event {seq}: the reviewer's name looks like patient data (a date, a long number or "
                                f"an e-mail address); the audit log must not hold it")
        if kind == "item":
            joint = joints.get(e["joint"])
            if joint is None:
                raise ReviewInvalid(f"event {seq}: the findings hold no joint {e['joint']}")
            if e["item"] not in reviewable_items(joint):
                raise ReviewInvalid(f"event {seq}: {e['joint']} {e['item']} is not an item the clinician decides on")
            if e["decision"] == "cleared":
                decisions.pop((e["joint"], e["item"]), None)
            else:
                if e["decision"] == "rejected" and text is None:
                    raise ReviewInvalid(f"event {seq}: the rejection of {e['joint']} {e['item']} has no comment")
                decisions[(e["joint"], e["item"])] = {"decision": e["decision"], "comment": text}
            reviewed_at = e["at"]
        elif kind == "analysis":
            if e["decision"] == "rejected":
                if text is None:
                    raise ReviewInvalid(f"event {seq}: the rejection of the analysis has no comment")
                analysis_rejected, comment = True, text
            else:
                analysis_rejected, comment = False, None
            reviewed_at = e["at"]
        elif kind == "reviewer":
            reviewer = e["name"].strip() or None
        # opened, saved: when the page was opened and the file saved; in the audit log only

    out = copy.deepcopy(findings)
    for j in out["joints"]:
        _set_side(j, decisions.get((j["side"], LATERALITY), {}).get("decision") == "accepted")
    order = {item: i for i, item in enumerate(REVIEW_ITEMS)}
    sides = {side: i for i, side in enumerate(("R", "L"))}
    items = [{"joint": s, "item": it, "decision": d["decision"], "comment": d["comment"]}
             for (s, it), d in sorted(decisions.items(), key=lambda kv: (sides[kv[0][0]], order[kv[0][1]]))]
    wrong_side = any(d["item"] == LATERALITY and d["decision"] == "rejected" for d in items)
    complete = bool(out["joints"]) and bool(reviewer) and all(
        (j["side"], it) in decisions for j in out["joints"] for it in reviewable_items(j))
    if analysis_rejected or wrong_side:
        status = "rejected"
    elif complete:
        status = "edited" if any(d["decision"] == "rejected" for d in items) or review["edits"] else "accepted"
    else:
        status = "pending"
    out["review"] = {"status": status, "reviewer": reviewer, "reviewed_at": reviewed_at,
                     "comment": comment if analysis_rejected else None, "items": items, "edits": review["edits"]}
    out["report_text"] = {"uk": None, "en": None}
    return out


# ---------------------------------------------------------------------------------- applying

@dataclass
class Applied:
    status: str
    findings: dict[str, Any]
    log: Path
    head: str
    written: list[Path]
    removed: list[Path]
    resumed: bool = False             # the log already held this application: only its files were written


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def log_path_for(findings: dict[str, Any], out_dir: str | Path, log: str | Path | None = None) -> Path:
    """The audit log: the one given, else the one the findings name, else audit-log.jsonl, in
    the output folder. Its name is written into the findings, so it is checked (no path)."""
    audit = findings["review"].get("audit")
    named = audit.get("log") if isinstance(audit, dict) else None
    p = Path(log) if log is not None else Path(out_dir) / (named if isinstance(named, str) else AUDIT_LOG)
    if not LOG_NAME_RE.match(p.name):
        raise ReviewInvalid("the audit log's file name may hold only letters, digits, '.', '_' and '-'")
    return p


def apply_review(findings: dict[str, Any], review_doc: dict[str, Any], out_dir: str | Path, *,
                 log: str | Path | None = None, review_bytes: bytes | None = None,
                 glossary: Glossary | None = None, now: _dt.datetime | None = None,
                 images: Mapping[str, bytes] | None = None) -> Applied:
    """Apply a saved review to the findings it was built from and write, in `out_dir`: the
    reviewed findings (tmj_findings.json), the planner flags (tmj_flags.json), the report pages
    (report.uk.html, report.en.html; removed for a rejected analysis, which gets no report) and
    the review pages already there, rebuilt; the events and the result go to the audit log
    first. Raises ReviewInvalid, ReviewRefused or GlossaryGap with nothing written."""
    from ..assemble import flags_from_findings
    from ..schemas import validation_errors
    from . import FINDINGS_FILE, REPORT_FILES, REPORT_LANGS, fill_report_text, report_html

    errs = validation_errors("findings", findings)
    if errs:
        raise ReviewInvalid("the findings do not match the schema: " + "; ".join(errs[:5]))
    errs = review_errors(findings)
    if errs:
        raise ReviewInvalid("the findings' review contradicts itself: " + "; ".join(errs[:5]))
    errs = validation_errors("review", review_doc)
    if errs:
        raise ReviewInvalid("the review file does not match its schema: " + "; ".join(errs[:5]))
    digest = findings_digest(findings)
    if review_doc["findings_sha256"] != digest:
        raise ReviewRefused(f"the review was saved from other findings ({review_doc['findings_sha256'][:12]}…, these "
                            f"are {digest[:12]}…): build the review page again from these findings")
    if review_doc["pseudo_id"] != findings["study"]["pseudo_id"]:
        raise ReviewRefused("the review names another study")
    out = Path(out_dir)
    log_file = log_path_for(findings, out, log)
    audit_log = read_audit_log(log_file)
    review_sha = _sha(review_bytes if review_bytes is not None else canonical(review_doc))
    refusal: ReviewRefused | None = None
    try:
        check_audit(findings, audit_log)
        resumed = False
    except ReviewRefused as exc:
        # the same application, interrupted after the log and before its files: completed (C-19)
        resumed, refusal = _logged_but_not_written(findings, review_doc, review_sha, audit_log), exc
        if not resumed:
            raise
    reviewed = derive_review(findings, review_doc)
    errs = review_errors(reviewed)
    if errs:                                         # derive_review keeps these by construction
        raise ReviewInvalid("the derived review contradicts itself: " + "; ".join(errs[:5]))

    now = now or _dt.datetime.now(_dt.timezone.utc)
    logged_at = now.isoformat(timespec="seconds")
    lines, prev, seq = [], audit_log.head, len(audit_log.lines)
    applied = _applied_event(reviewed, review_sha)
    for event in ([] if resumed else [*review_doc["events"], applied]):    # a resumed application is logged already
        seq += 1
        line = canonical({"seq": seq, "prev_sha256": prev, "logged_at": logged_at, "findings_sha256": digest,
                          "event": event})
        lines.append(line)
        prev = _sha(line)
    reviewed["review"]["audit"] = {"log": log_file.name, "head_sha256": prev}

    glossary = glossary or load_glossary()
    rejected = reviewed["review"]["status"] == "rejected"
    pages: dict[str, str] = {}
    if not rejected:
        pages = {REPORT_FILES[lang]: report_html(reviewed, lang, glossary, images) for lang in REPORT_LANGS}
        reviewed = fill_report_text(reviewed, glossary)
    errs = validation_errors("findings", reviewed)
    if errs:
        raise ReviewInvalid("the reviewed findings do not match the schema: " + "; ".join(errs[:5]))
    pages |= {name: build_review_page(reviewed, lang, glossary, images)
              for lang, name in REVIEW_PAGE_FILES.items() if (out / name).exists()}
    flags = flags_from_findings(reviewed, now=now)
    flags["source"]["findings_ref"] = f"sha256:{findings_digest(reviewed)}"
    errs = validation_errors("flags", flags)
    if errs:
        raise ReviewInvalid("the flags do not match the schema: " + "; ".join(errs[:5]))
    if resumed and refusal is not None and _all_written(out, reviewed, list(pages)):
        raise refusal                                # not interrupted: its files are there - a second application

    # everything is ready. A rejected analysis keeps no report: its old pages go first, before
    # anything is written, so an interruption never leaves a final report next to findings he
    # rejected (independent review of 2026-11-18, C-04); then the log, then the files it describes
    removed = []
    if rejected:
        for lang in REPORT_LANGS:
            stale = out / REPORT_FILES[lang]
            if stale.exists():
                stale.unlink()
                removed.append(stale)
    out.mkdir(parents=True, exist_ok=True)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    if lines:
        with open(log_file, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    written = []
    for name, text in [(FINDINGS_FILE, json.dumps(reviewed, ensure_ascii=False, indent=2) + "\n"),
                       ("tmj_flags.json", json.dumps(flags, ensure_ascii=False, indent=2) + "\n"),
                       *sorted(pages.items())]:
        _write(out / name, text)
        written.append(out / name)
    return Applied(reviewed["review"]["status"], reviewed, log_file, prev, written, removed, resumed)


def _all_written(out: Path, reviewed: dict[str, Any], pages: list[str]) -> bool:
    """Whether every file an application writes is there and is its own: the reviewed findings
    (their digest), the flags that name them and each page, which carries their digest. Then
    the application was not interrupted, and running it again is a second application."""
    from . import FINDINGS_FILE

    digest = findings_digest(reviewed)
    try:
        written = json.loads((out / FINDINGS_FILE).read_text(encoding="utf-8"))
        flags = json.loads((out / "tmj_flags.json").read_text(encoding="utf-8"))
        if not isinstance(written, dict) or not isinstance(flags, dict) or findings_digest(written) != digest:
            return False
        if (flags.get("source") or {}).get("findings_ref") != f"sha256:{digest}":
            return False
        return all(digest in (out / name).read_text(encoding="utf-8") for name in pages)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _applied_event(reviewed: dict[str, Any], review_sha: str) -> dict[str, Any]:
    return {"type": "applied", "status": reviewed["review"]["status"], "reviewer": reviewed["review"]["reviewer"],
            "review_sha256": review_sha, "result_findings_sha256": result_digest(reviewed)}


def _logged_but_not_written(findings: dict[str, Any], review_doc: dict[str, Any], review_sha: str,
                            log: AuditLog) -> bool:
    """Whether the log ends with exactly this application of this review to these findings - its
    events, then «applied» with this review file and this result, each entry naming these
    findings - after a log that ended with them. If its files are not all there (``_all_written``)
    the application was interrupted between the log and its files (independent review of
    2026-11-18, C-19): running it again writes the files the log already describes and appends
    nothing."""
    n = len(review_doc["events"]) + 1
    if len(log.entries) < n:
        return False
    tail = log.entries[-n:]
    digest = findings_digest(findings)
    if any(e.get("findings_sha256") != digest for e in tail):
        return False
    try:
        reviewed = derive_review(findings, review_doc)
    except ReviewInvalid:
        return False
    if [e.get("event") for e in tail] != [*review_doc["events"], _applied_event(reviewed, review_sha)]:
        return False
    try:
        check_audit(findings, AuditLog(log.path, log.lines[:-n], log.entries[:-n]))
    except ReviewRefused:
        return False
    return True


__all__ = ["AUDIT_LOG", "Applied", "AuditLog", "ReviewInvalid", "ReviewRefused", "apply_review", "check_audit",
           "derive_review", "log_path_for", "read_audit_log", "result_digest", "verify_review"]
