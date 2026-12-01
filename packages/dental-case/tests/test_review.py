"""Phase 3, the platform's review layer (review.py; decisions Д-50, Д-51; brief 4.3, 5.4, 5.6, 5.8): the clinician's
decisions of the platform's own level, one at a time, in a hash-chained journal, and what each changes in the case.
The fused phantom case of phase 2 (phantom_cases.py), with the shipped parameters: every pair of it waits for the
clinician or is stopped."""
from __future__ import annotations

import json
import shutil

import pytest

from dentalcase import (build, capabilities, case, confirmations, manifest, params as P, registration, review,
                        roles, scene)

from phantom_cases import CLINICIAN, CT, STUDY, TEST, rebuild

ASSISTANT = roles.Actor("assistant", "asst-01")
RIGHT_LOWER = {"scan_study": STUDY["right"], "jaw": "lower", "cbct_study": CT}
RIGHT_UPPER = {"scan_study": STUDY["right"], "jaw": "upper", "cbct_study": CT}
OTHER_LOWER = {"scan_study": STUDY["other"], "jaw": "lower", "cbct_study": CT}


@pytest.fixture
def case_copy(fused, tmp_path):
    """A copy of the fused case, made again by the code under test with the shipped parameters."""
    shutil.copytree(fused[0], tmp_path / "case", symlinks=True)
    return tmp_path / "case", manifest.refresh(tmp_path / "case")


def decide(case_dir, doc, kind, subject, answer, note=None, actor=CLINICIAN):
    """One decision, then the case made again (as the server does)."""
    review.decide(case_dir, doc, actor, kind, subject, answer, note)
    return manifest.refresh(case_dir)


def link_of(doc: dict, subject: dict) -> dict:
    return next(x for x in doc["links"] if x["link_id"] == f"scan:{subject['scan_study']}:{subject['jaw']}")


def regs_of(doc: dict, subject: dict) -> list[dict]:
    return review.pair_registrations(doc, subject)


def result(doc: dict, result_id: str) -> dict:
    return next(r for r in doc["module_results"] if r["result_id"] == result_id)


def fusion_of(doc: dict, subject: dict) -> dict:
    return result(doc, regs_of(doc, subject)[0]["result_id"])


# ------------------------------------------------------------------------------------------------ the case's starting point
def test_with_the_shipped_parameters_the_pairs_wait_for_the_clinician_or_are_stopped(case_copy):
    _, doc = case_copy
    assert [(r["identity"], r["side"]) for r in regs_of(doc, RIGHT_LOWER)] == [("not_assessed", "agrees")]
    assert [(r["identity"], r["side"]) for r in regs_of(doc, RIGHT_UPPER)] == [
        ("not_assessed", "laterality_not_cross_checked")]
    assert [r["identity"] for r in regs_of(doc, OTHER_LOWER)] == ["pair_inconsistent"]
    assert link_of(doc, RIGHT_LOWER)["reasons"] == ["awaiting_clinician"]
    assert doc["review"] == {"decisions": [], "journal_head": None}


# ------------------------------------------------------------------------------------------------ the journal
def test_a_decision_is_written_once_hash_chained_and_named_by_the_case(case_copy):
    case_dir, doc = case_copy
    entry = review.decide(case_dir, doc, CLINICIAN, "pair_identity", RIGHT_LOWER, "same_patient")
    assert entry["seq"] == 1 and entry["prev"] == review.GENESIS and entry["actor"] == {"role": "clinician",
                                                                                        "id": CLINICIAN.id}
    assert entry["basis"] == review.basis(doc, "pair_identity", RIGHT_LOWER) and len(entry["basis"]) >= 3
    assert entry["case_sha256"] == case.case_sha256(doc) and entry["hash"] == review._hash(entry)
    assert review.problems(case_dir) == []
    lines = (case_dir / review.JOURNAL).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0]) == entry
    assert "ts" not in entry and not any(k in entry for k in ("time", "at", "date"))     # no calendar time (Д-51)
    after = manifest.refresh(case_dir)
    assert after["review"]["journal_head"] == {"count": 1, "hash": entry["hash"]}
    assert [d["decision_id"] for d in after["review"]["decisions"]] == ["d1"]
    assert after["review"]["decisions"][0]["by"] == "clinician"
    assert CLINICIAN.id not in json.dumps(after)                     # the person's id stays in the journal


def test_the_journal_finds_an_edited_removed_or_cut_off_entry(case_copy):
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "same_patient")
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees")
    path = case_dir / review.JOURNAL
    good = path.read_bytes()
    lines = good.decode().splitlines()

    edited = json.loads(lines[0])
    edited["answer"] = "another_patient"
    edited["note"] = "a cause"
    path.write_text(json.dumps(edited) + "\n" + lines[1] + "\n", encoding="utf-8")
    assert any("altered" in p for p in review.problems(case_dir))
    with pytest.raises(review.JournalError):
        manifest.compose(case_dir)

    path.write_text(lines[0] + "\n", encoding="utf-8")                          # the end cut off
    assert any("head" in p for p in review.problems(case_dir))

    # the second entry chained to another one, its own hash made again: only the chain shows it
    second = json.loads(lines[1])
    second["prev"] = "f" * 64
    second["hash"] = review._hash(second)
    path.write_text(lines[0] + "\n" + json.dumps(second) + "\n", encoding="utf-8")
    head = (case_dir / review.HEAD).read_bytes()
    (case_dir / review.HEAD).write_text(json.dumps({"count": 2, "hash": second["hash"]}), encoding="utf-8")
    assert [p for p in review.problems(case_dir)] == ["entry 2: chain broken"]
    (case_dir / review.HEAD).write_bytes(head)

    path.write_bytes(good)                                                      # the head file removed
    (case_dir / review.HEAD).unlink()
    assert review.problems(case_dir) == ["the head is missing: the end of the journal cannot be checked"]
    (case_dir / review.HEAD).write_bytes(head)

    def rewritten(edit):
        """The journal written again whole by someone who knows the format: each entry edited, chained and hashed
        again, its head made to match - only a stored case version's head can show it."""
        prev, out = review.GENESIS, []
        for line in lines:
            e = json.loads(line)
            edit(e)
            e["prev"] = prev
            e["hash"] = prev = review._hash(e)
            out.append(json.dumps(e))
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        (case_dir / review.HEAD).write_text(json.dumps({"count": len(out), "hash": prev}), encoding="utf-8")

    # rewritten whole, with its head, as many entries as before: the chain holds, but not the head the stored case
    # was built with
    stored = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))["review"]["journal_head"]
    assert stored["count"] == len(lines) == 2
    rewritten(lambda e: e.update(note="rewritten") if e["answer"] not in review.CONFIRMING else None)
    rewritten(lambda e: e.update(answer="anatomy_changed", note="rewritten") if e["seq"] == 1 else None)
    assert review.problems(case_dir) == []
    assert review.problems(case_dir, heads=[stored]) == [
        "the journal no longer holds the head a stored case version was built with (entry 2)"]
    with pytest.raises(review.JournalError):
        manifest.compose(case_dir)
    # an entry of someone who may not decide, hashed and chained again: its actor is not a clinician's
    rewritten(lambda e: e.update(actor={"role": "assistant", "id": "asst-01"}) if e["seq"] == 2 else None)
    assert review.problems(case_dir) == ["entry 2: actor"]
    rewritten(lambda e: e.update(actor={"role": "clinician", "id": "dr demo 1"}) if e["seq"] == 2 else None)
    assert review.problems(case_dir) == ["entry 2: actor"]
    path.write_bytes(good)
    (case_dir / review.HEAD).write_bytes(head)
    assert review.problems(case_dir, heads=[stored]) == []


def test_every_stored_case_version_holds_its_head_in_the_journal(case_copy):
    """The review of 01.12 (finding 12): the journal cut back and its head rewritten, the case of an earlier
    decision put back as current - the versions under versions/ still name the later heads, and nothing is read."""
    from dentalcase import cli

    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "same_patient")
    second = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees")
    decide(case_dir, second, "pair_side", RIGHT_UPPER, "revoked", "looked again")
    lines = (case_dir / review.JOURNAL).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and review.problems(case_dir, heads=review.stored_heads(case_dir)) == []
    first = json.loads(lines[0])
    (case_dir / review.JOURNAL).write_text(lines[0] + "\n", encoding="utf-8")
    (case_dir / review.HEAD).write_text(json.dumps({"count": 1, "hash": first["hash"]}), encoding="utf-8")
    (case_dir / "case.json").write_bytes(case.canonical_bytes(doc))       # the version of the first decision
    assert review.problems(case_dir, heads=[doc["review"]["journal_head"]]) == []     # the current one alone holds
    assert review.problems(case_dir, heads=review.stored_heads(case_dir))
    with pytest.raises(review.JournalError):
        manifest.compose(case_dir)
    assert cli.main(["verify-logs", str(case_dir)]) == 1
    # the layer appends nothing to it: it reads every stored version's head first (the re-check of 01.12)
    with pytest.raises(review.JournalError):
        review.decide(case_dir, doc, CLINICIAN, "pair_side", RIGHT_UPPER, "side_agrees")
    assert len((case_dir / review.JOURNAL).read_text(encoding="utf-8").splitlines()) == 1
    # a line that is no object where a stored head points: reported, never a crash
    (case_dir / review.JOURNAL).write_text("[1, 2]\n", encoding="utf-8")
    found = review.problems(case_dir, heads=[{"count": 1, "hash": first["hash"]}, {"count": True, "hash": None}])
    assert sum("no longer holds" in p for p in found) == 2


def test_the_last_decision_on_a_subject_holds_and_a_revocation_takes_it_back(case_copy):
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "same_patient")
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "another_patient", "the arch form differs")
    assert [(d["answer"], d["decision_id"]) for d in doc["review"]["decisions"]] == [("another_patient", "d2")]
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "revoked", "decided too early")
    assert doc["review"]["decisions"] == [] and doc["review"]["journal_head"]["count"] == 3
    assert [r["identity"] for r in regs_of(doc, RIGHT_LOWER)] == ["not_assessed"]


# ------------------------------------------------------------------------------------------------ what the layer refuses
@pytest.mark.parametrize("kind, subject, answer, note, code", [
    ("pair_identity", RIGHT_LOWER, "another_patient", None, "note_required"),
    ("pair_identity", RIGHT_LOWER, "another_patient", "  ", "note_required"),
    ("pair_side", RIGHT_UPPER, "side_disagrees", None, "note_required"),
    ("pair_identity", RIGHT_LOWER, "mirrored_file", "seen on 2026-11-30", "note_identifier_suspect"),
    ("pair_identity", RIGHT_LOWER, "mirrored_file", "card 4111111111111111", "note_identifier_suspect"),
    ("pair_identity", RIGHT_LOWER, "mirrored_file", "x" * 201, "note_too_long"),
    ("pair_identity", RIGHT_LOWER, "mirrored_file", "two\nlines", "note_too_long"),
    ("pair_identity", RIGHT_LOWER, "maybe", None, "unknown_answer"),
    ("pair_identity", {**RIGHT_LOWER, "jaw": "both"}, "same_patient", None, "unknown_subject"),
    ("pair_verdict", RIGHT_LOWER, "same_patient", None, "unknown_kind"),
    ("pair_identity", {**RIGHT_LOWER, "scan_study": "scan-none"}, "same_patient", None, "subject_not_in_case"),
    ("pair_identity", OTHER_LOWER, "same_patient", None, "not_asked"),      # the platform found it inconsistent
    ("pair_side", RIGHT_LOWER, "side_agrees", None, "not_asked"),           # its side is cross-checked
    ("pair_identity", RIGHT_LOWER, "revoked", "nothing", "nothing_to_revoke"),
    ("result_use", {"result_sha256": "0" * 64}, "not_used", "absent", "subject_not_in_case"),
])
def test_a_decision_the_layer_does_not_take_is_refused_and_writes_nothing(case_copy, kind, subject, answer, note,
                                                                          code):
    case_dir, doc = case_copy
    with pytest.raises(review.DecisionRefused) as e:
        review.decide(case_dir, doc, CLINICIAN, kind, subject, answer, note)
    assert e.value.code == code
    assert not (case_dir / review.JOURNAL).exists()


def test_only_a_clinician_decides(case_copy):
    case_dir, doc = case_copy
    with pytest.raises(roles.PermissionDenied):
        review.decide(case_dir, doc, ASSISTANT, "pair_identity", RIGHT_LOWER, "same_patient")
    assert not (case_dir / review.JOURNAL).exists()


def test_a_decision_on_a_case_version_that_is_no_longer_current_is_refused(case_copy):
    case_dir, doc = case_copy
    review.decide(case_dir, doc, CLINICIAN, "pair_identity", RIGHT_LOWER, "same_patient")
    with pytest.raises(review.DecisionRefused) as e:          # the journal moved on, the case was not made again
        review.decide(case_dir, doc, CLINICIAN, "pair_side", RIGHT_UPPER, "side_agrees")
    assert e.value.code == "case_not_rebuilt"
    after = manifest.refresh(case_dir)
    with pytest.raises(review.DecisionRefused) as e:          # the clinician saw the version before it
        review.decide(case_dir, doc, CLINICIAN, "pair_side", RIGHT_UPPER, "side_agrees")
    assert e.value.code == "case_changed"
    with pytest.raises(review.DecisionRefused) as e:
        review.decide(case_dir, after, CLINICIAN, "pair_identity", RIGHT_LOWER, "same_patient")
    assert e.value.code == "already_decided"
    assert review.problems(case_dir) == [] and len(review.read(case_dir)) == 1


def test_the_layer_takes_one_decision_at_a_time():
    """No accept-all (brief 5.8): the layer has no call that takes several decisions."""
    import inspect

    params = inspect.signature(review.decide).parameters
    assert list(params)[:7] == ["case_dir", "doc", "actor", "kind", "subject", "answer", "note"]
    assert not [n for n in dir(review) if "all" in n.lower() or "bulk" in n.lower() or "many" in n.lower()]


# ------------------------------------------------------------------------------------------------ what each decision changes
def test_the_same_patient_confirms_the_identity_and_the_link_stays_approximate(case_copy):
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "same_patient")
    reg = regs_of(doc, RIGHT_LOWER)[0]
    assert reg["identity"] == "confirmed_by_clinician"
    assert next(c for c in reg["checks"] if c["check"] == "identity")["state"] == "not_assessed"   # the platform's
    assert reg["level"] == "approximate"                     # a confirmation never makes a link geometric
    lk = link_of(doc, RIGHT_LOWER)
    assert (lk["level"], lk["reasons"], lk["identity"]) == ("approximate", [], "confirmed_by_clinician")
    assert lk["path"] == [reg["transform_id"]]
    assert doc["review"]["decisions"][0]["state"] == "applied"
    # the upper jaw of the same visit still waits: its side is not cross-checked and its identity is its own pair's
    assert link_of(doc, RIGHT_UPPER)["reasons"] == ["awaiting_clinician"]
    assert case.problems(doc) == []


def test_the_upper_jaw_merges_only_with_both_its_identity_and_its_side_decided(case_copy):
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_agrees")
    reg = regs_of(doc, RIGHT_UPPER)[0]
    assert (reg["side"], reg["marks"]) == ("confirmed_by_clinician", ["mirror_not_excluded"])   # the mark stays
    assert link_of(doc, RIGHT_UPPER)["reasons"] == ["awaiting_clinician"]                       # the identity waits
    doc = decide(case_dir, doc, "pair_identity", RIGHT_UPPER, "same_patient")
    lk = link_of(doc, RIGHT_UPPER)
    assert (lk["level"], lk["reasons"], lk["side"]) == ("approximate", [], "confirmed_by_clinician")
    assert [d["state"] for d in doc["review"]["decisions"]] == ["applied", "applied"]


@pytest.mark.parametrize("cause", ["another_patient", "mirrored_file", "anatomy_changed"])
def test_a_cause_named_stops_the_pair(case_copy, cause):
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, cause, "seen in the evidence")
    assert [r["identity"] for r in regs_of(doc, RIGHT_LOWER)] == ["pair_inconsistent"]
    lk = link_of(doc, RIGHT_LOWER)
    assert (lk["level"], lk["path"], lk["reasons"]) == ("semantic", [], ["pair_inconsistent"])
    assert doc["review"]["decisions"][0]["state"] == "applied"


def test_a_side_that_disagrees_stops_the_pair(case_copy):
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_side", RIGHT_LOWER, "side_disagrees", "the arch is mirrored")
    assert [r["side"] for r in regs_of(doc, RIGHT_LOWER)] == ["laterality_conflict"]
    assert link_of(doc, RIGHT_LOWER)["reasons"][0] == "laterality_conflict"


def test_a_cause_named_for_a_pair_the_platform_stopped_keeps_it_stopped(case_copy):
    case_dir, doc = case_copy
    before = link_of(doc, OTHER_LOWER)
    doc = decide(case_dir, doc, "pair_identity", OTHER_LOWER, "another_patient", "another arch")
    assert link_of(doc, OTHER_LOWER) == before
    assert doc["review"]["decisions"][0]["state"] == "applied"


def test_a_result_the_clinician_does_not_use_is_refused_and_its_contradictions_go(case_copy):
    case_dir, doc = case_copy
    fusion = fusion_of(doc, OTHER_LOWER)
    cited = [c for c in doc["contradictions"] if fusion["result_id"] in c["sources"]]
    assert cited                                             # the other anatomy's tooth contradictions
    doc = decide(case_dir, doc, "result_use", {"result_sha256": fusion["sha256"]}, "not_used",
                 "another patient's scan visit")
    refused = next(r for r in doc["module_results"] if r["sha256"] == fusion["sha256"])
    assert (refused["accepted"], refused["rejection"]) == (False, {"code": "rejected_by_clinician",
                                                                   "codes": ["decision=d1"]})
    assert doc["null_reasons"][f"/module_results/{doc['module_results'].index(refused)}/kind"]["reason"] == \
        "rejected_by_clinician"
    assert not [c for c in doc["contradictions"] if refused["result_id"] in c["sources"]]
    assert regs_of(doc, OTHER_LOWER) == []                   # nothing rests on it any more
    assert doc["review"]["decisions"][0]["state"] == "applied"
    # its report stays open, so that the decision can be looked at again (Д-71); nothing of it is drawn
    kept = [v for v in doc["views"] if v["result_id"] == refused["result_id"]]
    assert kept and {v["role"] for v in kept} == {"report"} and all(v["accepted"] for v in kept)
    assert refused["result_id"] not in json.dumps(scene.scene(doc, None, P.load()))
    assert case.problems(doc) == [] and build.verify(case_dir) == []
    # taken back: the result and its contradictions return
    doc = decide(case_dir, doc, "result_use", {"result_sha256": fusion["sha256"]}, "revoked", "the right visit")
    back = next(r for r in doc["module_results"] if r["sha256"] == fusion["sha256"])
    assert back["accepted"] and len([c for c in doc["contradictions"] if back["result_id"] in c["sources"]]) == \
        len(cited)


def test_a_decision_whose_results_changed_is_stale_shown_and_never_applied(case_copy):
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "same_patient")
    assert {r["identity"] for r in regs_of(doc, RIGHT_LOWER)} == {"confirmed_by_clinician"}
    # the same decision found bound to other bytes than the pair's results now: stale, and the pair waits again
    changed = json.loads(json.dumps(doc))
    changed["review"]["decisions"][0]["basis"] = ["0" * 64]
    registration.apply(changed, P.load())
    assert changed["review"]["decisions"][0]["state"] == "stale"
    assert {r["identity"] for r in regs_of(changed, RIGHT_LOWER)} == {"not_assessed"}
    assert "awaiting_clinician" in link_of(changed, RIGHT_LOWER)["reasons"]
    fusion = fusion_of(doc, RIGHT_LOWER)
    doc = decide(case_dir, doc, "result_use", {"result_sha256": fusion["sha256"]}, "not_used", "run it again")
    states = {d["kind"]: d["state"] for d in doc["review"]["decisions"]}
    assert states == {"pair_identity": "stale", "result_use": "applied"}
    # the pair has no registration now; were the fusion back with other bytes, the old decision would still be stale
    assert regs_of(doc, RIGHT_LOWER) == []


def test_a_pair_stopped_by_its_inconsistency_or_a_side_conflict_is_asked_neither(case_copy):
    """Д-57 (the review of 01.12): neither a confirmation of the identity nor of the side is waited for on a pair the
    platform's own checks stop - an inconsistency or a side conflict; a cause and a disagreement always are."""
    _, doc = case_copy
    assert review.asked(doc, "pair_identity", RIGHT_UPPER, "same_patient")
    assert review.asked(doc, "pair_side", RIGHT_UPPER, "side_agrees")
    conflict = json.loads(json.dumps(doc))
    for g in review.pair_registrations(conflict, RIGHT_UPPER):         # the mirror check finds the sides contradict
        mirror = next(c for c in g["checks"] if c["check"] == "mirror_excluded")
        mirror.update(state="failed", codes=["laterality_conflict"])
    assert not review.asked(conflict, "pair_identity", RIGHT_UPPER, "same_patient")
    assert not review.asked(conflict, "pair_side", RIGHT_UPPER, "side_agrees")
    inconsistent = json.loads(json.dumps(doc))
    for g in review.pair_registrations(inconsistent, RIGHT_UPPER):
        next(c for c in g["checks"] if c["check"] == "identity").update(state="failed", codes=["planted"])
    assert not review.asked(inconsistent, "pair_identity", RIGHT_UPPER, "same_patient")
    assert not review.asked(inconsistent, "pair_side", RIGHT_UPPER, "side_agrees")
    for d in (conflict, inconsistent):
        assert review.asked(d, "pair_identity", RIGHT_UPPER, "another_patient")
        assert review.asked(d, "pair_side", RIGHT_UPPER, "side_disagrees")


def test_a_confirmation_is_asked_only_where_the_platform_did_not_assess_the_identity(case_copy):
    """Д-57: «той самий пацієнт» is asked only where the identity is not assessed. With bounds the right visit's lower
    jaw meets (test values only), the platform assessed its identity itself: nothing to confirm there."""
    case_dir, doc = case_copy
    assessed = rebuild(case_dir, TEST)
    states = {next(c for c in g["checks"] if c["check"] == "identity")["state"] for g in regs_of(assessed, RIGHT_LOWER)}
    assert states == {"passed"}
    assert review.asked(assessed, "pair_identity", RIGHT_LOWER, "same_patient") is False
    assert review.asked(doc, "pair_identity", RIGHT_LOWER, "same_patient") is True     # shipped parameters: it waits


def test_a_note_holds_no_date_number_or_hash_in_any_form():
    """The review of 01.12 (finding 11): a note is a person's free text, screened more than a module's code."""
    for note in ("01.12.26", "1 грудня 2026", "2026/12", "Dec 1, 2026", "+380 67 123 45 67", "12.2026", "з 1 грудня",
                 "a" * 3 + "3e2cbb75f398224de8a44cca1df58a367b33350b63859e6bfa626deafcbcc8b6",
                 "123e4567-e89b-12d3-a456-426614174000", "4111 1111 1111 1111", "2091-03-04", "12345", "грудень 2026",
                 "21 травня", "травень 2091", "3 may", "Dec. 1", "лист. 5", "12 марта", "on Sept 3",
                 # the re-check of 01.12: ordinals, a month alone, days without a year, Roman months, phones
                 "1-го грудня", "21-го травня", "першого грудня", "1st December", "3rd of May", "the first of May",
                 "01.12", "1.12", "on 1/12", "1.XII.2026", "1 XII 2026", "1 дек.", "1 12 26", "31 12 26", "у грудні",
                 "067-123-45-67", "(067) 123-45-67", "067.123.45.67", "0671234567", "в мае", "2091-12"):
        assert review.note_problem("another_patient", note) == "note_identifier_suspect", note
    # a word that only begins like a month is not one: a clinician's reason is not refused for it
    for note in ("another arch", "зуб 36 інший", "зуби 11, 12, 13", "16-26 зміщені", "зміщення 0.5 мм", "x",
                 "травма 21 зуба", "margin 2 mm", "decay 36", "separate 2 scans", "серпоподібний 3", "may differ",
                 "36 decay", "2 margins", "11 травматичний",
                 # tooth lists, measurements with their unit, a tooth written with a dot, Roman classes
                 "11 12 13 14 зміщені", "16 26 36 46 інші", "11-13 21-23 інші", "margin 0.25-0.30 mm", "1.12 мм",
                 "1.6 і 2.6 зміщені", "клас II за Енглем", "36 II клас", "both may differ", "the second may be mirrored",
                 "11, 12, 13, 14, 2.5 мм"):
        assert review.note_problem("another_patient", note) is None, note
    assert review.note_problem("another_patient", "інша дуга \ud83d") == "note_not_text"        # an emoji cut in half


def test_a_stop_whose_results_changed_still_stops_and_is_asked_again(case_copy):
    """Д-69 (the review of 01.12, finding 13): a cause named or a side that disagrees, made stale by new results,
    still stops the pair (Р-14: a false merge is worse than a needless refusal) and the queue asks to look again."""
    case_dir, doc = case_copy
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "another_patient", "another arch")
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_disagrees", "the export is mirrored")
    assert {r["identity"] for r in regs_of(doc, RIGHT_LOWER)} == {"pair_inconsistent"}
    assert {r["side"] for r in regs_of(doc, RIGHT_UPPER)} == {"laterality_conflict"}
    assert not [i for i in confirmations.items(doc) if i["what"] == "decision_stale"]
    changed = json.loads(json.dumps(doc))
    for d in changed["review"]["decisions"]:
        d["basis"] = ["0" * 64]                    # bound to other bytes than the pairs' results now
    registration.apply(changed, P.load())
    assert [d["state"] for d in changed["review"]["decisions"]] == ["stale", "stale"]
    assert {r["identity"] for r in regs_of(changed, RIGHT_LOWER)} == {"pair_inconsistent"}
    assert {r["side"] for r in regs_of(changed, RIGHT_UPPER)} == {"laterality_conflict"}
    assert link_of(changed, RIGHT_LOWER)["level"] == "semantic"
    stale = [i for i in confirmations.items(changed) if i["what"] == "decision_stale"]
    assert sorted((i["decision"]["kind"], i["detail"]) for i in stale) == [
        ("pair_identity", f"lower:{CT}:pair_identity"), ("pair_side", f"upper:{CT}:pair_side")]
    # the answers the layer takes on each now (the re-check of 01.12): revoke it, or decide anew what is asked
    answers = {i["decision"]["kind"]: i["answers"] for i in stale}
    assert answers == {"pair_identity": ["same_patient", "another_patient", "mirrored_file", "anatomy_changed", "revoked"],
                       "pair_side": ["side_agrees", "side_disagrees", "revoked"]}
    assert case.problems(changed) == []


def test_a_pair_the_clinician_stopped_asks_no_confirmation_of_the_other_kind(case_copy):
    """The re-check of 01.12: a stop of one kind in force - a cause named, a side that disagrees - stops the pair, so
    the other kind's confirmation is not asked (Д-57); the same kind may be decided anew. Both kinds' stops gone stale
    on one pair are two items of the queue, each with its own id and the answers the layer takes."""
    case_dir, doc = case_copy
    assert review.asked(doc, "pair_identity", RIGHT_UPPER, "same_patient")
    doc = decide(case_dir, doc, "pair_side", RIGHT_UPPER, "side_disagrees", "the export is mirrored")
    assert not review.asked(doc, "pair_identity", RIGHT_UPPER, "same_patient")
    with pytest.raises(review.DecisionRefused) as e:
        review.decide(case_dir, doc, CLINICIAN, "pair_identity", RIGHT_UPPER, "same_patient")
    assert e.value.code == "not_asked"
    assert review.asked(doc, "pair_side", RIGHT_UPPER, "side_agrees")              # its own kind: decided anew
    doc = decide(case_dir, doc, "pair_identity", RIGHT_UPPER, "another_patient", "another arch")
    assert not review.asked(doc, "pair_side", RIGHT_UPPER, "side_agrees")
    changed = json.loads(json.dumps(doc))
    for d in changed["review"]["decisions"]:
        d["basis"] = ["0" * 64]
    registration.apply(changed, P.load())
    stale = [i for i in confirmations.items(changed) if i["what"] == "decision_stale"]
    assert len(stale) == 2 and len({i["item_id"] for i in stale}) == 2
    assert {i["decision"]["kind"]: i["answers"] for i in stale} == {
        "pair_identity": ["another_patient", "mirrored_file", "anatomy_changed", "revoked"],
        "pair_side": ["side_disagrees", "revoked"]}
    items = confirmations.items(changed)
    assert len({i["item_id"] for i in items}) == len(items)


def test_a_stale_cause_the_queue_asks_anew_is_asked_once(case_copy):
    """A cause named on a pair the platform itself found inconsistent, gone stale: the queue asks for its cause again
    (pair_cause) - once, not also as a stale decision."""
    case_dir, doc = case_copy
    assert [i["what"] for i in confirmations.items(doc) if (i["decision"] or {}).get("subject") == OTHER_LOWER] == \
        ["pair_cause"]
    doc = decide(case_dir, doc, "pair_identity", OTHER_LOWER, "another_patient", "another arch")
    assert [i["what"] for i in confirmations.items(doc) if (i["decision"] or {}).get("subject") == OTHER_LOWER] == []
    changed = json.loads(json.dumps(doc))
    changed["review"]["decisions"][0]["basis"] = ["0" * 64]
    registration.apply(changed, P.load())
    assert changed["review"]["decisions"][0]["state"] == "stale"
    assert [i["what"] for i in confirmations.items(changed)
            if (i["decision"] or {}).get("subject") == OTHER_LOWER] == ["pair_cause"]


def test_a_confirmation_written_where_the_case_does_not_wait_for_it_is_not_applied(case_copy):
    """A decision the layer would refuse (not asked), found in the journal (written by an older version, or the case
    changed under it): shown as not applied, the platform's stop kept."""
    case_dir, doc = case_copy
    entries = review.read(case_dir)
    entry = {"schema": review.SCHEMA, "seq": 1, "prev": review.GENESIS,
             "actor": {"role": "clinician", "id": CLINICIAN.id}, "kind": "pair_identity", "subject": OTHER_LOWER,
             "basis": review.basis(doc, "pair_identity", OTHER_LOWER), "answer": "same_patient", "note": None,
             "case_sha256": case.case_sha256(doc)}
    entry["hash"] = review._hash(entry)
    assert entries == []
    review._append(case_dir, entry)
    # a side agreed on a pair whose side the modules contradict (the mirrored scan's lower jaw)
    mirrored = {"scan_study": STUDY["mirrored"], "jaw": "lower", "cbct_study": CT}
    assert [r["side"] for r in regs_of(doc, mirrored)] == ["laterality_conflict"]
    side = {"schema": review.SCHEMA, "seq": 2, "prev": entry["hash"],
            "actor": {"role": "clinician", "id": CLINICIAN.id}, "kind": "pair_side", "subject": mirrored,
            "basis": review.basis(doc, "pair_side", mirrored), "answer": "side_agrees", "note": None,
            "case_sha256": case.case_sha256(doc)}
    side["hash"] = review._hash(side)
    review._append(case_dir, side)
    doc = manifest.refresh(case_dir)
    assert [d["state"] for d in doc["review"]["decisions"]] == ["not_applicable", "not_applicable"]
    assert [r["identity"] for r in regs_of(doc, OTHER_LOWER)] == ["pair_inconsistent"]
    assert [r["side"] for r in regs_of(doc, mirrored)] == ["laterality_conflict"]


def test_the_parser_finds_a_decision_or_its_effect_edited_into_the_document(case_copy):
    case_dir, doc = case_copy
    fusion = fusion_of(doc, OTHER_LOWER)
    doc = decide(case_dir, doc, "pair_identity", RIGHT_LOWER, "same_patient")

    def found(edit) -> list[str]:
        d = json.loads(json.dumps(doc))
        edit(d)
        return case.problems(d)

    def says(edit, words: str) -> bool:
        return any(words in p for p in found(edit))

    assert found(lambda d: d["review"]["decisions"][0].update(state="not_applicable"))
    assert found(lambda d: d["review"]["decisions"][0].update(answer="another_patient", note="x"))
    assert says(lambda d: d["review"]["decisions"].append(dict(d["review"]["decisions"][0], decision_id="d2")),
                "one decision per subject and per id")
    assert says(lambda d: d["review"].update(journal_head=None), "decisions without the journal's head")
    assert says(lambda d: d["review"]["decisions"][0].update(decision_id="d9"), "a decision after the journal's head")
    i = doc["module_results"].index(fusion)
    assert says(lambda d: d["module_results"][i].update(accepted=False, rejection={"code": "rejected_by_clinician",
                                                                                   "codes": ["decision=d1"]}),
                "refused as rejected by the clinician without that decision")
    not_used = {"decision_id": "d1", "kind": "result_use", "subject": {"result_sha256": fusion["sha256"]},
                "basis": [fusion["sha256"]], "answer": "not_used", "note": "another visit", "by": "clinician",
                "state": "applied"}
    assert says(lambda d: d["review"].update(decisions=[not_used]), "not used, and it is accepted")
    assert found(lambda d: next(r for r in d["registrations"] if r["scan_study"] == STUDY["right"]
                                and r["jaw"] == "lower").update(identity="consistent"))
    assert case.problems(doc) == []


def test_the_clinician_resolves_the_case_to_an_approximate_merge(case_copy):
    """The story of the review layer on the fused case: the merge of the scans with the CBCT («корені й кістка
    зведено з коронками») is stopped by the contradictions of two visits of another anatomy; the clinician decides
    those visits' fusions are not used (the contradictions go), then confirms each remaining pair it waits for; the
    merge becomes available - approximate, with its notices (with the shipped parameters nothing is geometric)."""
    case_dir, doc = case_copy

    def merge(d):
        return next(o for o in d["outputs"] if o["output_id"] == "roots_bone_merged_with_crowns")

    assert (merge(doc)["assessment"], merge(doc)["reason"]) == ("not_assessed", "contradiction_unresolved")
    for visit in ("mirrored", "other"):
        f = fusion_of(doc, {"scan_study": STUDY[visit], "jaw": "lower", "cbct_study": CT})
        doc = decide(case_dir, doc, "result_use", {"result_sha256": f["sha256"]}, "not_used", "not this patient")
    assert doc["contradictions"] == []
    assert (merge(doc)["assessment"], merge(doc)["reason"]) == ("not_assessed", "awaiting_clinician")
    waiting = [x for x in doc["links"] if x["link_id"].startswith("scan:") and x["reasons"] == ["awaiting_clinician"]]
    assert len(waiting) == 5
    for x in waiting:
        pair = {"scan_study": x["study_key"], "jaw": x["jaw"], "cbct_study": CT}
        if x["side"] == "laterality_not_cross_checked":
            doc = decide(case_dir, doc, "pair_side", pair, "side_agrees")
        doc = decide(case_dir, doc, "pair_identity", pair, "same_patient")
    m = merge(doc)
    assert m["assessment"] == "available" and "approximate_link" in m["notices"]
    assert all(c.endswith(":level=approximate") for c in m["platform_blocks"])
    assert {d["state"] for d in doc["review"]["decisions"]} == {"applied"}
    assert case.problems(doc) == [] and build.verify(case_dir) == []
