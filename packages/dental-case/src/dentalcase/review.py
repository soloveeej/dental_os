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

A pair is a scan's jaw with a CBCT, or - phase 4 - a face scan with the study it is registered with: a scan visit
(its upper jaw) or another face scan (`{"face_study", "with_study"}`; decision Д-96). The two kinds of pair decision
mean the same for it. Between two face scans the platform never assesses the identity itself (brief 10): the pair
always waits for the clinician's `same_patient`.

Each decision is bound to its basis - the sha256 of the results it is about. When they change, the decision is
`stale` and shown so: a stale confirmation is never applied (the pair waits again), a stale stop - a cause named, a side
that disagrees - still stops until the clinician revokes it or decides again, and the queue asks for it (decision
Д-69; Р-14: a false merge is worse than a needless refusal). The last decision on a subject wins. Every answer but the
two confirmations carries a note of at most `NOTE_MAX` characters on one line, with nothing that looks like a date,
a phone or card number or a hash (`note_suspect`).

The journal `review/journal.jsonl` is append-only and hash-chained after dental-photo's audit log: each entry holds the
hash of the one before (`prev`) and its own (`hash`, SHA-256 of the entry's canonical JSON without it), with a head
file (`review/journal.head.json`: the count and the last hash). Every case version names the journal's head it was
built with (`review.journal_head`), so a journal edited after a version was stored no longer holds that version's
head. Every stored case version names the head it was built with, and the journal must still hold each of them
(`stored_heads`). It holds no calendar date or time (privacy rule 4; Д-51): its order is the sequence number. One
writer at a time (the case's lock).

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
    # the clinician's own entry in a lens's draft problem list (phase 5, Д-143): its note is the entry; its basis the
    # results the lens's question rests on, so that it goes stale when they change
    "lens_entry": ("entry", "revoked"),
}
CONFIRMING = ("same_patient", "side_agrees")             # no note needed
CAUSES = ("another_patient", "mirrored_file", "anatomy_changed")
STOPS = CAUSES + ("side_disagrees",)                    # the answers that stop a pair, stale or not (Д-69)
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
def is_face_pair(subject: dict) -> bool:
    return "face_study" in subject


def subject_key(kind: str, subject: dict) -> str:
    if kind == "result_use":
        return f"result_use:{subject['result_sha256']}"
    if kind == "lens_entry":
        return f"lens_entry:{subject['lens']}:{subject['question']}"
    if is_face_pair(subject):       # `/` is in no study key: never the key of a scan's pair
        return f"{kind}:face_pair/{subject['face_study']}/{subject['with_study']}"
    return f"{kind}:{subject['scan_study']}:{subject['jaw']}:{subject['cbct_study']}"


def pair_key(subject: dict) -> tuple:
    """The pair of a subject as the registrations name it: (scan study, jaw, CBCT study), or for a face scan
    ("face", face study, the study it is registered with) - `faces.pair_of`. A pair of two face scans is named in
    one order only (`faces.pair_studies`: the two studies, whichever was placed on which): a subject that names
    them the other way round is no pair of the case."""
    if is_face_pair(subject):
        return ("face", subject["face_study"], subject["with_study"])
    return (subject["scan_study"], subject["jaw"], subject["cbct_study"])


def _subject_ok(kind: str, subject) -> bool:
    if not isinstance(subject, dict):
        return False
    if kind == "result_use":
        return set(subject) == {"result_sha256"} and isinstance(subject["result_sha256"], str) \
            and _SHA.fullmatch(subject["result_sha256"]) is not None
    if kind == "lens_entry":
        from . import lenses as L

        return set(subject) == {"lens", "question"} and subject["lens"] in L.LENS_IDS \
            and isinstance(subject["question"], str) and subject["question"] in L.question_ids(subject["lens"])
    if set(subject) & {"lens", "question"}:
        return False
    if set(subject) == {"face_study", "with_study"}:
        return all(isinstance(subject[k], str) and _KEY.fullmatch(subject[k]) for k in ("face_study", "with_study")) \
            and subject["face_study"] != subject["with_study"]
    return set(subject) == {"scan_study", "jaw", "cbct_study"} and subject["jaw"] in ("upper", "lower") \
        and all(isinstance(subject[k], str) and _KEY.fullmatch(subject[k]) for k in ("scan_study", "cbct_study"))


def pair_registrations(doc: dict, subject: dict) -> list[dict]:
    """The registrations of the pair (two fusions of one pair are one pair: registration.links; so are two
    registrations of one face scan with one study)."""
    if is_face_pair(subject):
        from . import faces as F

        return [r for r in doc["face_registrations"] if F.pair_of(r) == pair_key(subject)]
    return [r for r in doc["registrations"] if r["scan_study"] == subject["scan_study"] and r["jaw"] == subject["jaw"]
            and r["cbct_study"] == subject["cbct_study"]]


def weighed_registrations(doc: dict, subject: dict) -> list[dict]:
    """The registrations of the pair that say something of it: of a face pair, those that registered - one
    dental-face wrote with `registered: false` placed nothing and is no evidence either way (it stays a record of
    the pair: a decision's basis and its evidence hold it). Of a scan's pair, all of them."""
    regs = pair_registrations(doc, subject)
    return [r for r in regs if r["module_values"]["registered"]] if is_face_pair(subject) else regs


def registration_id(reg: dict) -> str:
    return reg["face_registration_id"] if "face_registration_id" in reg else reg["registration_id"]


def platform_side(reg: dict) -> str:
    """The side of a registration by the platform's own checks, before any decision."""
    from . import faces as F
    from . import registration as R

    return (F.side_state if "face_registration_id" in reg else R.side_state)(reg["checks"])[0]


def basis(doc: dict, kind: str, subject: dict) -> list[str]:
    """The sha256 of the results the subject is about, as the document holds them now: of a pair, every result its
    registrations rest on (the fusion, the scan's document, the CBCT's analysis, the planner files; of a face pair
    the registration, the face scan placed and the scan's document or the other face scan); of a result, its own.
    Empty when the document holds none of them."""
    sha = {r["result_id"]: r["sha256"] for r in doc["module_results"]}
    if kind == "result_use":
        return [subject["result_sha256"]] if subject["result_sha256"] in sha.values() else []
    if kind == "lens_entry":
        from . import lenses as L

        return sorted({sha[i] for i in L.question_results(doc, subject["lens"], subject["question"])})
    # of a face pair, the registrations that say something of it (`weighed_registrations`): an attempt that did not
    # hold is no part of what a confirmation rests on - one more of them, or one fewer, leaves a decision as it is.
    # A pair that holds nothing else is still its records (a cause can be named on it)
    out = set()
    for r in weighed_registrations(doc, subject) or pair_registrations(doc, subject):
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


# What a note may not hold (privacy rule 4): a date in any common form, a phone or card number, a hash or a UUID. A
# person's free text is screened more than a module's code is (`adapters.suspect`); what cannot be told from a tooth
# list or a measurement is refused, and the clinician writes it another way (the page says so: «без дат і номерів»).
#
# A month named is part of a date: a note names none - Ukrainian, Russian and English months as whole words and their
# abbreviations with a period (a word that only begins like one, «травма», "margin", "decay", is not one); "may",
# «май» and "march", which also mean other things, only beside a day or an ordinal.
_MONTH_WORDS = re.compile(
    r"\b(?:січ(?:ень|ня|ні)|лют(?:ий|ого|ому|ім)|берез(?:ень|ня|ні)|квіт(?:ень|ня|ні)|трав(?:ень|ня|ні)"
    r"|черв(?:ень|ня|ні)|лип(?:ень|ня|ні)|серп(?:ень|ня|ні)|верес(?:ень|ня|ні)|жовт(?:ень|ня|ні)"
    r"|листопад(?:а|і|ом)?|груд(?:ень|ня|ні)"
    r"|january|february|april|june|july|august|september|october|november|december"
    r"|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec"
    r"|январ[ьяе]|феврал[ьяе]|марта?|марте|апрел[ьяе]|мая|мае|июн[ьяе]|июл[ьяе]|августа?|августе"
    r"|сентябр[ьяе]|октябр[ьяе]|ноябр[ьяе]|декабр[ьяе])\b"
    r"|(?<!\w)(?:січ|лют|бер|берез|квіт|трав|черв|лип|серп|вер|верес|жовт|лист|листоп|груд"
    r"|янв|фев|февр|мар|апр|июн|июл|авг|сен|сент|окт|ноя|нояб|дек)\.",
    re.I)
_AMBIGUOUS_MONTH = (r"(?:may|май|march)")
_MONTH_BESIDE_A_DAY = re.compile(
    rf"(?<!\d)\d{{1,2}}\s*(?:-?\s*(?:го|ого|е|ге|ше|тє|й)|st|nd|rd|th)?\s*(?:of\s+)?{_AMBIGUOUS_MONTH}\b"
    rf"|\b{_AMBIGUOUS_MONTH}\.?\s*\d{{1,2}}(?:st|nd|rd|th)?(?!\d)"
    r"|\b(?:(?:twenty|thirty)[\s-]?)?(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh"
    r"|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth)"
    rf"\s+of\s+{_AMBIGUOUS_MONTH}\b",                    # "the first of May"; "the second may differ" is no date
    re.I)
_DAY, _MON = r"(?:0?[1-9]|[12]\d|3[01])", r"(?:0?[1-9]|1[0-2])"
_DATE_DIGITS = re.compile(
    rf"(?<![\d.,]){_DAY}\s*[./-]\s*{_MON}\s*[./-]\s*(?:\d{{4}}|\d{{2}})(?![\d.,]?\d)"          # 1.12.26, 01/12/2026
    rf"|(?<!\d)(?:19|20)\d\d\s*[./-]\s*{_MON}(?:\s*[./-]\s*{_DAY})?(?!\d)"                   # 2026-12(-01), 2026/12
    rf"|(?<![\d.,]){_MON}\s*[./-]\s*(?:19|20)\d\d(?!\d)")                                  # 12.2026, 12/2026
_DAY_MONTH = re.compile(                                                                  # 01.12, 1/12 - no year
    rf"(?<![\d.,/]){_DAY}\s*[./]\s*{_MON}(?![\d.,/]?\d)"
    r"(?!\s*(?:мм|mm|см|cm|мкм|µm|um|°|%|град|deg)(?!\w))", re.I)
_ROMAN_MONTH = re.compile(                                                                # 1.XII.2026, 1 XII 2026
    rf"(?<![\w.]){_DAY}\s*[./-]\s*(?:XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)(?![A-Za-z])"
    rf"|(?<![\w.]){_DAY}\s+(?:XII|XI|IX|X|VIII|VII|VI|IV|V|III|II|I)\s+(?:\d{{4}}|\d{{2}})(?!\d)")
_HEXLIKE = re.compile(r"[0-9a-f]{8}(?:-?[0-9a-f]{4}){3}-?[0-9a-f]{12}|(?<![0-9a-z])[0-9a-f]{8,}(?![0-9a-z])", re.I)
_DIGIT_RUN = re.compile(r"\d(?:[\s()+/-]*\d){6,}|\d{2,}(?:\.\d{2,}){2,}")     # 7+ digits however grouped: a phone, a card
_NUMBER = re.compile(r"\d+")
_FDI = re.compile(r"[1-4][1-8]|[5-8][1-5]")            # a tooth's FDI number: permanent 11-48, primary 51-85


def _teeth(text: str) -> list[int] | None:
    """The numbers of `text` when every one of them is a tooth's FDI number (a list of teeth), else None."""
    numbers = _NUMBER.findall(text)
    return [int(n) for n in numbers] if numbers and all(_FDI.fullmatch(n) for n in numbers) else None


def _spaced_date(note: str) -> bool:
    """A day, a month and a year written with spaces only («1 12 26»): refused unless the three are teeth in order
    (a list «11 12 13» is told from a date by nothing else)."""
    nums = [(m.start(), m.end(), m.group()) for m in _NUMBER.finditer(note)]
    for a, b, c in zip(nums, nums[1:], nums[2:]):
        if not (note[a[1]:b[0]].isspace() and note[b[1]:c[0]].isspace()):
            continue
        if a[0] > 0 and note[a[0] - 1] in ".,":
            continue                                       # the decimal part of a number
        if c[1] < len(note) and note[c[1]] in ".,":
            continue
        if not (re.fullmatch(_DAY, a[2]) and re.fullmatch(_MON, b[2]) and len(c[2]) in (2, 4)):
            continue
        teeth = _teeth(" ".join((a[2], b[2], c[2])))
        if teeth is None or not teeth[0] < teeth[1] < teeth[2]:
            return True
    return False


def note_suspect(note: str) -> bool:
    """Whether a note holds something like a date (in digits, words, ordinals or Roman numerals, with or without its
    year), a phone or card number, a hash or a UUID (decision Д-76, the re-check of 01.12). Tooth lists («11 12 13
    14», «11-13, 21-23», «1.6 і 2.6») and measurements with their unit («0.25-0.30 мм», «1.12 мм») pass."""
    if adapters.suspect(note) or _HEXLIKE.search(note) or _MONTH_WORDS.search(note) or \
            _MONTH_BESIDE_A_DAY.search(note) or _DATE_DIGITS.search(note) or _ROMAN_MONTH.search(note) or \
            _spaced_date(note):
        return True
    for m in _DAY_MONTH.finditer(note):
        if not re.fullmatch(r"[1-8]\.[1-8]", m.group()):     # «1.6»: a tooth written with a dot, not a date
            return True
    return any(_teeth(m.group()) is None for m in _DIGIT_RUN.finditer(note))


def date_words(text: str) -> bool:
    """A date written in words, in Roman numerals, spaced or in digits with its year - the parts of `note_suspect` a
    module's codes and words are screened with (phase 5, decision Д-169): a hash there is the module's own reference,
    and a run of digits a literature year or a measurement («Steiner 1953 (130 чи 131°)»), never a note."""
    return bool(_MONTH_WORDS.search(text) or _MONTH_BESIDE_A_DAY.search(text) or _ROMAN_MONTH.search(text)
                or _DATE_DIGITS.search(text) or _spaced_date(text)
                or any(not re.fullmatch(r"[1-8]\.[1-8]", m.group()) for m in _DAY_MONTH.finditer(text)))


def key_suspect(key: str) -> bool:
    """A study key an answer names (`intake.py`): screened as a note, its `-` and `_` read as spaces, with at most one
    run of digits, of at most three (the platform's own keys are a name and a number: `scan-2`, `cbct-1`)."""
    runs = _NUMBER.findall(key)
    return note_suspect(re.sub(r"[-_]", " ", key)) or len(runs) > 1 or any(len(r) > 3 for r in runs)


def note_problem(answer: str, note) -> str | None:
    """Why a note is not taken (None when it is): every answer but a confirmation needs one; it is short text on one
    line with nothing that looks like a date, a phone or card number or a hash (a patient identifier must not reach the
    journal)."""
    if note is None:
        return None if answer in CONFIRMING else "note_required"
    if not isinstance(note, str) or not note.strip():
        return None if answer in CONFIRMING else "note_required"
    if len(note) > NOTE_MAX or "\n" in note or "\r" in note:
        return "note_too_long"
    try:
        note.encode("utf-8")
    except UnicodeEncodeError:                 # a lone surrogate (an emoji cut in half): not text the journal can keep
        return "note_not_text"
    if note_suspect(note):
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
        c = h.get("count") if isinstance(h, dict) else None
        held = isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= len(entries) and \
            (GENESIS if c == 0 else (entries[c - 1].get("hash") if isinstance(entries[c - 1], dict) else None)) == \
            h.get("hash")
        if not held:
            out.append(f"the journal no longer holds the head a stored case version was built with (entry {c})")
    return out


def stored_heads(case_dir) -> list[dict]:
    """The journal heads every stored case version names (the current one and those under `versions/`; a version of
    an earlier schema without a review names none): the journal must still hold each of them."""
    case_dir = Path(case_dir)
    out = []
    for p in [case_dir / "case.json"] + sorted((case_dir / "versions").glob("*.json")):
        if not p.is_file():
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            continue                       # the builder and the parser say what is wrong with such a file
        head = (doc.get("review") or {}).get("journal_head") if isinstance(doc, dict) else None
        if isinstance(head, dict) and head not in out:
            out.append(head)
    return out


def read(case_dir, heads=()) -> list[dict]:
    """The journal's entries, checked (`JournalError` when it is not intact, or when it no longer holds one of
    `heads`)."""
    found = problems(case_dir, heads=heads)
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
        entries = read(case_dir, heads=stored_heads(case_dir))      # nothing appended to a journal cut back (Д-77)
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
    for the clinician (the identity not assessed, the side not cross-checked, by the registration's own checks) and
    the pair is not stopped - by those checks, or by the clinician's stop of the other kind; not used only for a
    result the platform takes. A cause, a disagreement and a revocation are always taken."""
    if kind == "result_use":
        return answer != "not_used" or any(r["sha256"] == subject["result_sha256"] and r["accepted"]
                                           for r in doc["module_results"])
    if kind == "lens_entry":                     # the clinician's own, whenever the lens shows the question
        return True
    regs = weighed_registrations(doc, subject)
    idents = [next(c for c in r["checks"] if c["check"] in ("identity", "face_identity"))["state"] for r in regs]
    sides = [platform_side(r) for r in regs]
    # Д-57: a pair stopped asks for neither - by the platform's own checks, or by the clinician's stop of the other kind
    # in force (a cause named stops its side, a side that disagrees its identity: the re-check of 01.12). A face pair
    # that a failed check of its own stops - its inputs, its state, its region, its fit - is stopped whatever is
    # answered (the review of phase 4, R4-09; its re-check, RC4-04)
    from . import faces as F

    pair = pair_decisions(doc).get(pair_key(subject), {})
    stopped = "failed" in idents or "laterality_conflict" in sides or \
        (is_face_pair(subject) and any(F.check_stops(r["checks"]) for r in regs)) or \
        any(d["answer"] in STOPS for k, d in pair.items() if k != kind)
    if answer == "same_patient":
        return not stopped and any(s not in ("passed", "failed") for s in idents)
    if answer == "side_agrees":
        return not stopped and "laterality_not_cross_checked" in sides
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
    """{pair: {kind: decision}} of the pair decisions in force - a pair as `pair_key` names it: (scan_study, jaw,
    cbct_study), or ("face", face_study, with_study) - those whose basis still holds, and every stop whatever its
    basis (a stale cause or disagreement stops until it is revoked: Д-69)."""
    out: dict = {}
    for d in doc["review"]["decisions"]:
        if d["kind"] in ("result_use", "lens_entry"):         # not of a pair
            continue
        if basis(doc, d["kind"], d["subject"]) != d["basis"] and d["answer"] not in STOPS:
            continue
        out.setdefault(pair_key(d["subject"]), {})[d["kind"]] = d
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
        elif d["kind"] == "lens_entry":
            out.append("applied")
        else:
            regs = weighed_registrations(doc, d["subject"])
            if d["answer"] in CAUSES or d["answer"] == "side_disagrees":
                out.append("applied")
            elif d["kind"] == "pair_identity":
                out.append("applied" if any(platform[registration_id(r)][0] == "not_assessed" for r in regs)
                           else "not_applicable")
            else:
                out.append("applied" if any(platform[registration_id(r)][1] == "laterality_not_cross_checked"
                                            for r in regs) else "not_applicable")
    return out
