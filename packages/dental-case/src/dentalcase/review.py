"""The platform's review layer: the clinician's decisions of the platform's own level (brief 5.8; PLT-REV-02;
decisions Д-50, Д-51).

Three kinds, one decision at a time, by a clinician (`roles.PERMISSIONS["review_finding"]`):

- `pair_identity` - whether a scan's jaw and a CBCT are one patient. `same_patient` counts only where the platform's
  identity of the pair is `not_assessed` (with the shipped parameters: always, decision Д-31): it becomes
  `confirmed_by_clinician`. A cause named - `another_patient`, `mirrored_file`, `anatomy_changed` (brief 4.3) - stops
  the pair (`pair_inconsistent`); a pair the platform found inconsistent stays stopped whatever is decided, and the
  cause named is shown with it (decision Р-14: a false merge is worse than a needless refusal).
- `pair_side` - whether the side of the pair agrees. `side_agrees` counts only where the platform's side is
  `laterality_not_cross_checked` (brief 5.4: then the merge waits for the clinician): it becomes
  `confirmed_by_clinician`; `side_disagrees` stops the pair (`laterality_conflict`).
- `result_use` - `not_used`: the builder refuses the module result with `rejected_by_clinician`, so nothing rests on it
  and a contradiction it was part of is no longer found (brief 5.6: the clinician decides which source is wrong; the
  platform never does).

`revoked` takes a subject's decision back. A confirmation never makes a link geometric: the registration's own checks
decide its level (with the shipped parameters approximate). The platform never marks a module's result reviewed: that
is the module's own tool (brief 5.8).

Each decision is bound to its basis - the sha256 of the results it is about. When they change, the decision is
`stale`: shown, never applied. The last decision on a subject wins. Every answer but the two confirmations carries a
note, screened like a module's text (no date, no long number, no hash-like string), at most `NOTE_MAX` characters.

The journal `review/journal.jsonl` is append-only and hash-chained after dental-photo's audit log: each entry holds the
hash of the one before (`prev`) and its own (`hash`, SHA-256 of the entry's canonical JSON without it), with a head
file (`review/journal.head.json`: the count and the last hash). Every case version names the journal's head it was
built with (`review.journal_head`), so a journal edited after a version was stored no longer holds that version's
head. It holds no calendar date or time (privacy rule 4; Д-51): its order is the sequence number. One writer at a time
(the case's lock).

What the chain shows and what it does not: an entry edited, removed, added outside the layer or cut off the end, and a
journal that no longer holds a stored case version's head. It holds no secret key (dental-photo signs its head with an
HMAC under its store's key; a key here needs the clinic's key store, an open question): one who rewrites the whole
journal, its head and every case version consistently is not stopped by it. A failure between an entry and its head
(a power cut) leaves the journal one entry ahead of its head: it is then refused like an edit - fail closed - until a
person checks that entry (`dentalcase verify-logs`).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from . import adapters, locks, roles

SCHEMA = "dental-case/review/0.1"
JOURNAL = "review/journal.jsonl"
HEAD = "review/journal.head.json"
LOCK = "case.lock"                  # the case's own lock (build.LOCK): a decision and a build never interleave
GENESIS = "0" * 64
NOTE_MAX = 200
KINDS = {
    "pair_identity": ("same_patient", "another_patient", "mirrored_file", "anatomy_changed", "revoked"),
    "pair_side": ("side_agrees", "side_disagrees", "revoked"),
    "result_use": ("not_used", "revoked"),
}
CONFIRMING = ("same_patient", "side_agrees")             # no note needed
CAUSES = ("another_patient", "mirrored_file", "anatomy_changed")
STATES = ("applied", "stale", "not_applicable")
ENTRY_KEYS = {"schema", "seq", "prev", "actor", "kind", "subject", "basis", "answer", "note", "case_sha256", "hash"}
_SHA = re.compile(r"[0-9a-f]{64}")
_KEY = re.compile(r"[a-z][a-z0-9_-]{0,63}")


class JournalError(ValueError):
    """The journal is not one this module wrote, or it was changed: nothing is read from it."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems[:5]))
        self.problems = problems


class DecisionRefused(ValueError):
    """A decision the layer does not take; `code` says why (a glossary term `review_refused_<code>`)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


# ------------------------------------------------------------------------------------------------ subjects and bases
def subject_key(kind: str, subject: dict) -> str:
    if kind == "result_use":
        return f"result_use:{subject['result_sha256']}"
    return f"{kind}:{subject['scan_study']}:{subject['jaw']}:{subject['cbct_study']}"


def _subject_ok(kind: str, subject) -> bool:
    if not isinstance(subject, dict):
        return False
    if kind == "result_use":
        return set(subject) == {"result_sha256"} and isinstance(subject["result_sha256"], str) \
            and _SHA.fullmatch(subject["result_sha256"]) is not None
    return set(subject) == {"scan_study", "jaw", "cbct_study"} and subject["jaw"] in ("upper", "lower") \
        and all(isinstance(subject[k], str) and _KEY.fullmatch(subject[k]) for k in ("scan_study", "cbct_study"))


def pair_registrations(doc: dict, subject: dict) -> list[dict]:
    """The registrations of the pair (two fusions of one pair are one pair: registration.links)."""
    return [r for r in doc["registrations"] if r["scan_study"] == subject["scan_study"] and r["jaw"] == subject["jaw"]
            and r["cbct_study"] == subject["cbct_study"]]


def basis(doc: dict, kind: str, subject: dict) -> list[str]:
    """The sha256 of the results the subject is about, as the document holds them now: of a pair, every result its
    registrations rest on (the fusion, the scan's document, the CBCT's analysis, the planner files); of a result, its
    own. Empty when the document holds none of them."""
    sha = {r["result_id"]: r["sha256"] for r in doc["module_results"]}
    if kind == "result_use":
        return [subject["result_sha256"]] if subject["result_sha256"] in sha.values() else []
    out = set()
    for r in pair_registrations(doc, subject):
        out.add(sha[r["result_id"]])
        out.update(sha[v] for v in r["pairing"].values() if v is not None)
    return sorted(out)


CASE_ENTRY_KEYS = {"decision_id", "kind", "subject", "basis", "answer", "note", "by"}


def case_entry_problems(d) -> list[str]:
    """Why `d` is not a decision of the case document's review (its state aside): `for_case` writes them."""
    if not isinstance(d, dict) or set(d) != CASE_ENTRY_KEYS:
        return ["not a decision of the review layer"]
    out = []
    if not isinstance(d["decision_id"], str) or not re.fullmatch(r"d[1-9][0-9]{0,5}", d["decision_id"]):
        out.append("its id")
    if d["kind"] not in KINDS or not _subject_ok(d["kind"], d["subject"]) or d["answer"] not in KINDS[d["kind"]] \
            or d["answer"] == "revoked":
        out.append("its kind, subject or answer")
    if not isinstance(d["basis"], list) or not d["basis"] or d["basis"] != sorted(set(d["basis"])) \
            or not all(isinstance(b, str) and _SHA.fullmatch(b) for b in d["basis"]) \
            or (d["kind"] == "result_use" and d["basis"] != [d["subject"]["result_sha256"]]):
        out.append("its basis")
    if d["answer"] in KINDS.get(d["kind"], ()) and (note_problem(d["answer"], d["note"]) or (
            d["note"] is not None and (not isinstance(d["note"], str) or not d["note"].strip()))):
        out.append("its note")
    if d["by"] != "clinician":
        out.append("who decided")
    return out


def note_problem(answer: str, note) -> str | None:
    """Why a note is not taken (None when it is): every answer but a confirmation needs one; it is short text with
    nothing that looks like a date, a long number or a hash (a patient identifier must not reach the journal)."""
    if note is None:
        return None if answer in CONFIRMING else "note_required"
    if not isinstance(note, str) or not note.strip():
        return None if answer in CONFIRMING else "note_required"
    if len(note) > NOTE_MAX or "\n" in note or "\r" in note:
        return "note_too_long"
    if adapters.suspect(note):
        return "note_identifier_suspect"
    return None


# ------------------------------------------------------------------------------------------------------- the journal
def _canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _hash(entry: dict) -> str:
    return hashlib.sha256(_canonical({k: v for k, v in entry.items() if k != "hash"})).hexdigest()


def _entry_problems(e, n: int) -> list[str]:
    if not isinstance(e, dict) or set(e) != ENTRY_KEYS:
        return [f"entry {n}: not an entry of the journal"]
    out = []
    if e["schema"] != SCHEMA:
        out.append(f"entry {n}: schema")
    if e["seq"] != n:
        out.append(f"entry {n}: sequence")
    a = e["actor"]
    if not isinstance(a, dict) or set(a) != {"role", "id"} or a["role"] != "clinician" or not roles.valid_id(a["id"]):
        out.append(f"entry {n}: actor")
    if e["kind"] not in KINDS or not _subject_ok(e["kind"], e["subject"]) or e["answer"] not in KINDS[e["kind"]]:
        out.append(f"entry {n}: kind, subject or answer")
    if not isinstance(e["basis"], list) or not all(isinstance(b, str) and _SHA.fullmatch(b) for b in e["basis"]) \
            or e["basis"] != sorted(set(e["basis"])) or (e["answer"] != "revoked" and not e["basis"]):
        out.append(f"entry {n}: basis")
    if e["answer"] in KINDS.get(e["kind"], ()) and note_problem(e["answer"], e["note"]):
        out.append(f"entry {n}: note")
    if e["note"] is not None and not isinstance(e["note"], str):
        out.append(f"entry {n}: note")
    if not isinstance(e["case_sha256"], str) or not _SHA.fullmatch(e["case_sha256"]):
        out.append(f"entry {n}: case version")
    return out


def _read_lines(case_dir: Path) -> list[dict]:
    path = Path(case_dir) / JOURNAL
    if not path.exists():
        return []
    entries = []
    for n, line in enumerate(path.read_bytes().split(b"\n"), 1):
        if not line.strip():
            continue
        try:
            entries.append(json.loads(line.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise JournalError([f"line {n}: not JSON"]) from None
    return entries


def _head(case_dir: Path):
    path = Path(case_dir) / HEAD
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"count": None, "hash": None}


def problems(case_dir, heads=()) -> list[str]:
    """Why the journal is not intact (empty when it is): an entry that is not one of this layer, a broken chain or an
    altered entry, a head that does not match its end (entries cut off or added outside the layer), and - for each
    head of `heads` (a stored case version's `review.journal_head`) - a journal that no longer holds it."""
    case_dir = Path(case_dir)
    try:
        entries = _read_lines(case_dir)
    except JournalError as e:
        return e.problems
    out, prev = [], GENESIS
    for n, e in enumerate(entries, 1):
        out += _entry_problems(e, n)
        if isinstance(e, dict):
            if e.get("prev") != prev:
                out.append(f"entry {n}: chain broken")
            if e.get("hash") != _hash(e):
                out.append(f"entry {n}: entry altered")
            prev = e.get("hash")
    head = _head(case_dir)
    if head is None:
        if entries:
            out.append("the head is missing: the end of the journal cannot be checked")
    elif head != {"count": len(entries), "hash": prev}:
        out.append(f"the journal ends at entry {len(entries)}, its head at entry {head.get('count')}: entries were "
                   "cut off or added outside the review layer")
    for h in heads:
        if h is None:
            continue
        c = h.get("count")
        if not isinstance(c, int) or c < 0 or c > len(entries) or \
                ((entries[c - 1].get("hash") if c else GENESIS) != h.get("hash")):
            out.append(f"the journal no longer holds the head a stored case version was built with (entry {c})")
    return out


def read(case_dir) -> list[dict]:
    """The journal's entries, checked (`JournalError` when it is not intact)."""
    found = problems(case_dir)
    if found:
        raise JournalError(found)
    return _read_lines(Path(case_dir))


def head_of(entries: list[dict]) -> dict | None:
    return {"count": len(entries), "hash": entries[-1]["hash"]} if entries else None


def _append(case_dir: Path, entry: dict) -> None:
    path = case_dir / JOURNAL
    path.parent.mkdir(parents=True, exist_ok=True)
    line = _canonical(entry) + b"\n"
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)
    from .build import _atomic_write
    _atomic_write(case_dir / HEAD, _canonical({"count": entry["seq"], "hash": entry["hash"]}) + b"\n")


# ------------------------------------------------------------------------------------------------------ deciding
def decide(case_dir, doc: dict, actor: roles.Actor, kind: str, subject: dict, answer: str, note=None) -> dict:
    """Write one decision into the journal; returns its entry. `doc` is the case version the clinician saw: the
    decision is bound to the basis it holds and names it. Refused (`DecisionRefused`): a role without the right, an
    unknown kind, subject or answer, a subject the case does not hold (no basis), a note missing or not taken, a case
    version that is no longer the current one, a decision that is the subject's decision already (nothing to change).
    The caller makes the case again afterwards (`manifest.refresh`)."""
    from . import case as C

    roles.require(actor, "review_finding")
    if kind not in KINDS:
        raise DecisionRefused("unknown_kind", str(kind))
    if not _subject_ok(kind, subject):
        raise DecisionRefused("unknown_subject")
    if answer not in KINDS[kind]:
        raise DecisionRefused("unknown_answer", str(answer))
    why = note_problem(answer, note)
    if why:
        raise DecisionRefused(why)
    note = note.strip() if isinstance(note, str) and note.strip() else None
    case_dir = Path(case_dir)
    with locks.exclusive(case_dir / LOCK, "a decision", wait=30.0):
        current = C.load(case_dir / "case.json", derived=False)
        if C.case_sha256(current) != C.case_sha256(doc):
            raise DecisionRefused("case_changed", "the case changed since it was shown: show it again")
        entries = read(case_dir)
        if current["review"]["journal_head"] != head_of(entries):
            raise DecisionRefused("case_not_rebuilt", "the case was not made again after the last decision")
        base = basis(doc, kind, subject)
        last = in_force(entries).get(subject_key(kind, subject))
        if answer == "revoked":
            if last is None:
                raise DecisionRefused("nothing_to_revoke")
            base = base or last["basis"]
        elif not base:
            raise DecisionRefused("subject_not_in_case")
        elif last is not None and last["answer"] == answer and last["basis"] == base and last["note"] == note:
            raise DecisionRefused("already_decided")
        elif not asked(doc, kind, subject, answer):
            raise DecisionRefused("not_asked", "the case does not wait for this answer here")
        entry = {"schema": SCHEMA, "seq": len(entries) + 1, "prev": entries[-1]["hash"] if entries else GENESIS,
                 "actor": {"role": actor.role, "id": actor.id}, "kind": kind, "subject": dict(subject),
                 "basis": base, "answer": answer, "note": note, "case_sha256": C.case_sha256(doc)}
        entry["hash"] = _hash(entry)
        _append(case_dir, entry)
        return entry


def asked(doc: dict, kind: str, subject: dict, answer: str) -> bool:
    """Whether the case waits for `answer` on the subject: a confirmation only where the platform's own value waits
    for the clinician (the identity not assessed, the side not cross-checked, by the registration's own checks); not
    used only for a result the platform takes. A cause, a disagreement and a revocation are always taken."""
    from . import registration as R

    if kind == "result_use":
        return answer != "not_used" or any(r["sha256"] == subject["result_sha256"] and r["accepted"]
                                           for r in doc["module_results"])
    regs = pair_registrations(doc, subject)
    if answer == "same_patient":
        return any(next(c for c in r["checks"] if c["check"] == "identity")["state"] not in ("passed", "failed")
                   for r in regs)
    if answer == "side_agrees":
        return any(R.side_state(r["checks"])[0] == "laterality_not_cross_checked" for r in regs)
    return True


def in_force(entries: list[dict]) -> dict:
    """The decision in force per subject: the last one, unless it was revoked."""
    last = {}
    for e in entries:
        last[subject_key(e["kind"], e["subject"])] = e
    return {k: e for k, e in last.items() if e["answer"] != "revoked"}


def for_case(entries: list[dict]) -> dict:
    """What the case document holds of the journal (`review`, without the states, which the builder derives): the
    decisions in force, in the order they were made, by role only (the person's id stays in the journal), and the
    journal's head."""
    ds = sorted(in_force(entries).values(), key=lambda e: e["seq"])
    return {"decisions": [{"decision_id": f"d{e['seq']}", "kind": e["kind"], "subject": e["subject"],
                           "basis": e["basis"], "answer": e["answer"], "note": e["note"], "by": e["actor"]["role"]}
                          for e in ds],
            "journal_head": head_of(entries)}


# ------------------------------------------------------------------------------------------------- what they change
def withdrawn(review: dict) -> dict:
    """{sha256: decision_id} of the results the clinician decided are not used (stale ones too: the builder applies
    a decision only to a result with exactly its sha256, which is the whole of its basis)."""
    return {d["basis"][0]: d["decision_id"] for d in review["decisions"] if d["kind"] == "result_use"
            and d["answer"] == "not_used" and len(d["basis"]) == 1}


def pair_decisions(doc: dict) -> dict:
    """{(scan_study, jaw, cbct_study): {kind: decision}} of the pair decisions whose basis still holds."""
    out: dict = {}
    for d in doc["review"]["decisions"]:
        if d["kind"] == "result_use":
            continue
        if basis(doc, d["kind"], d["subject"]) != d["basis"]:
            continue
        s = d["subject"]
        out.setdefault((s["scan_study"], s["jaw"], s["cbct_study"]), {})[d["kind"]] = d
    return out


def decided(pair: dict, identity: str, side: str) -> tuple[str, str]:
    """A registration's identity and side after the clinician's decisions on its pair."""
    d = pair.get("pair_identity")
    if d is not None:
        if d["answer"] == "same_patient" and identity == "not_assessed":
            identity = "confirmed_by_clinician"
        elif d["answer"] in CAUSES:
            identity = "pair_inconsistent"
    d = pair.get("pair_side")
    if d is not None:
        if d["answer"] == "side_agrees" and side == "laterality_not_cross_checked":
            side = "confirmed_by_clinician"
        elif d["answer"] == "side_disagrees":
            side = "laterality_conflict"
    return identity, side


def states(doc: dict, platform: dict) -> list[str]:
    """The state of each decision of `doc["review"]` (in order): `stale` when its basis no longer holds; `applied`
    when it changes what the case shows (a cause or a disagreement always stops; a confirmation counts where the
    platform's value waits for it; a result not used is refused); else `not_applicable`. `platform`: {registration_id:
    (identity, side)} as the platform's own checks give them, before any decision."""
    rejected = {r["sha256"]: (r["rejection"] or {}).get("code") for r in doc["module_results"]}
    out = []
    for d in doc["review"]["decisions"]:
        if basis(doc, d["kind"], d["subject"]) != d["basis"]:
            out.append("stale")
        elif d["kind"] == "result_use":
            out.append("applied" if rejected.get(d["basis"][0]) == "rejected_by_clinician" else "not_applicable")
        else:
            regs = pair_registrations(doc, d["subject"])
            if d["answer"] in CAUSES or d["answer"] == "side_disagrees":
                out.append("applied")
            elif d["kind"] == "pair_identity":
                out.append("applied" if any(platform[r["registration_id"]][0] == "not_assessed" for r in regs)
                           else "not_applicable")
            else:
                out.append("applied" if any(platform[r["registration_id"]][1] == "laterality_not_cross_checked"
                                            for r in regs) else "not_applicable")
    return out
