"""О2 (а): the journal of the prior from data on the cases whose side is known.

Every case with a usable Л6 mark (from stage 3 also the contour traced by the detector) carries, in its output,
``doubling.Ar.prior_check`` — what the module would have chosen without the mark and how sure it was (measure.py,
``_prior_check``).  This module sums those records up and applies the clinician's rule (О2, 03.11):

* «confident» cases — where without the mark one value would have been shown (Ar shown, the side chosen by the prior,
  P(other side) below other_side_min_probability);
* the first ``confident_cases`` (100) of them: ``max_wrong`` (5) wrong or fewer — the prior fits the patients, the
  rule of Н5 may replace (в) (``other_side_with_prior: threshold``); one more — it does not: widen the prior so that the
  wrong share among the confident in the journal falls to the threshold (б), and go on checking;
* with a truly 2.5 % wrong share the rule raises a false alarm in ~4 % of the series of 100, it finds 10 % with
  probability ~94 % and 5 % with ~38 % (``operating_characteristics``).

The known side of the mark is the annotator's; a detector's (stage 3) has errors of its own, so the wrong share
measured with it is an upper bound: the prior's error plus the detector's.  П2 (б, 06.11): a mark the output does not
use because the side of the marked contour is uncertain (a small rotation) is recorded too, its side by the sign of the
offset — the mark's own errors then count as the prior's, an upper bound too, but the journal sees the small rotation,
where the prior chooses the side nearly alone.  П1 (а, 06.11): a marked Ar the safeguard hides is recorded as well.
Records carry no personal data — the case_id of the output is the pseudonymous one of the shared table of IDs.
"""

from __future__ import annotations

import json
import math
from pathlib import Path


def binom_tail(n: int, k: int, p: float) -> float:
    """P(X ≥ k) for X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    return float(sum(math.comb(n, i) * p ** i * (1.0 - p) ** (n - i) for i in range(k, n + 1)))


def operating_characteristics(confident_cases: int, max_wrong: int, shares=(0.025, 0.05, 0.10)) -> dict:
    """The probability that the rule flags the prior (≥ max_wrong + 1 wrong among confident_cases) at a true wrong
    share p — the false alarm at the threshold, the power at the shares that matter."""
    return {f"{p:g}": binom_tail(confident_cases, max_wrong + 1, p) for p in shares}


def summarize(records, confident_cases: int = 100, max_wrong: int = 5) -> dict:
    """The records (in the order the cases came) summed up: how many with a known side, shown without the mark, with
    the side chosen by the prior, confident; the wrong among them; the verdict of the rule on the first
    ``confident_cases`` confident ones — ``collecting`` (fewer yet; ``failed`` as soon as max_wrong + 1 are wrong, more
    cases cannot undo that), ``passed`` or ``failed``."""
    recs = [r for r in records if isinstance(r, dict)]
    chose = [r for r in recs if r.get("prior_chose") and r.get("shown_without_mark")]
    conf = [r for r in recs if r.get("confident")]
    first = conf[:confident_cases]
    wrong_first = sum(1 for r in first if r.get("agrees") is False)
    # П2 (б): the records of marks the output did not use (the side of the marked contour uncertain, a small rotation)
    # — their side by the sign of the offset, so a «wrong» one may be the mark's error; П1 (а): the marked Ar the
    # safeguard hid (the case shows no Ar; without the mark it is never «confident» unless the prior lifts the safeguard)
    unc = [r for r in recs if (r.get("known_side") or {}).get("source") == "marked_sign"]
    if wrong_first > max_wrong:
        verdict = "failed"
    elif len(first) >= confident_cases:
        verdict = "passed"
    else:
        verdict = "collecting"
    return {
        "records": len(recs),
        "shown_without_mark": sum(1 for r in recs if r.get("shown_without_mark")),
        "prior_chose": len(chose),
        "prior_chose_wrong": sum(1 for r in chose if r.get("agrees") is False),
        "confident": len(conf),
        "confident_wrong": sum(1 for r in conf if r.get("agrees") is False),
        "uncertain_marks": {"records": len(unc), "confident": sum(1 for r in unc if r.get("confident")),
                            "confident_wrong": sum(1 for r in unc if r.get("confident") and r.get("agrees") is False)},
        # огляд П (m1): П1 — a USABLE mark whose Ar the safeguard hid; an unused (uncertain) mark at a significant
        # rotation is hidden as any unmarked case is
        "hidden_with_mark": sum(1 for r in recs if r.get("with_mark") == "hidden_by_safeguard"
                                and (r.get("known_side") or {}).get("source") == "marked"),
        "rule": {"confident_cases": confident_cases, "max_wrong": max_wrong, "evaluated": len(first),
                 "wrong": wrong_first, "verdict": verdict,
                 "wrong_uncertain_marks": sum(1 for r in first if r.get("agrees") is False
                                              and (r.get("known_side") or {}).get("source") == "marked_sign")},
        "operating_characteristics": operating_characteristics(confident_cases, max_wrong)}


class JournalError(ValueError):
    """Records that cannot be put in one order (Р17: numbers from more than one folder of outputs)."""


def _no(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 1 else None


def read_records(paths, ar_code: str = "Ar") -> list:
    """The ``prior_check`` records of the case outputs (``*_ceph*.json``; a directory — all of them), each with its
    case_id, study and file.  огляд О (M3): one record per image (case_id and study — ceph, ceph2 …, етап 2) — the
    latest (the larger ``record_no``) when an image comes twice (a copy, the directory and the file both given, or
    measured again); in the order the cases were FIRST recorded (``first_record_no``, огляд О2 N3: a case measured again
    keeps its place among «the first 100»), records without a number after them by case_id.  Р17 (13.11): numbers, not
    times — ``dentalceph measure`` (write_case) numbers the records of its folder, so numbered records from more than
    one folder have no common order: an error (``JournalError``).  A path that does not exist is an error."""
    files = []
    for p in paths:
        p = Path(p)
        if not p.exists():
            raise FileNotFoundError(f"немає {p}")
        files += sorted(p.glob("*_ceph*.json")) if p.is_dir() else [p]
    by_case, folders = {}, set()
    for f in dict.fromkeys(Path(f_).resolve() for f_ in files):
        try:
            doc = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        ent = ((doc.get("doubling") or {}).get(ar_code)) if isinstance(doc, dict) else None
        rec = ent.get("prior_check") if isinstance(ent, dict) else None
        if not isinstance(rec, dict):
            continue
        r = {**rec, "case_id": doc.get("case_id"), "study": doc.get("study") or "ceph", "file": str(f)}
        r["record_no"] = _no(r.get("record_no"))
        r["first_record_no"] = _no(r.get("first_record_no")) or r["record_no"]
        if r["record_no"] is not None:
            folders.add(str(Path(f).parent))
        # етап 2: один запис на знімок — ID пацієнта й знімок (ceph, ceph2 …), не лише ID
        key = (r["case_id"], r["study"]) if r["case_id"] is not None else str(f)
        old = by_case.get(key)
        if old is not None:
            # огляд О2 (N3): the content of the latest record, the place of the first one — of the same prior (огляд
            # О3, T3: under another prior the journal starts anew)
            new_, old_ = (old, r) if (r["record_no"] or 0) < (old["record_no"] or 0) else (r, old)
            sha_ = lambda x_: (x_.get("prior") or {}).get("file_sha256")       # noqa: E731
            firsts = [n_ for n_ in (new_.get("first_record_no"),
                                    old_.get("first_record_no") if sha_(old_) == sha_(new_) else None) if n_]
            r = {**new_, "first_record_no": min(firsts) if firsts else None}
        by_case[key] = r
    if len(folders) > 1:
        raise JournalError(f"журнал апріорного — з однієї теки виходів: номери записів (Р17) ставить measure у межах своєї "
                           f"теки, а тут теки {len(folders)} — спільного порядку «перших 100» між ними немає; дайте "
                           "одну теку ceph/ (чи файли з неї)")
    return sorted(by_case.values(), key=lambda r: (r.get("first_record_no") is None, r.get("first_record_no") or 0,
                                                   str(r.get("case_id")), str(r.get("study")), r["file"]))


def by_prior(records) -> dict:
    """огляд О (M3): the records grouped by the prior that made them (the sha256 of its file; ``None`` — not said)."""
    out = {}
    for r in records:
        out.setdefault((r.get("prior") or {}).get("file_sha256"), []).append(r)
    return out
