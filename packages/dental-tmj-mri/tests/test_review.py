"""Stage R, part 2 (ADR-0022): the clinician's review page, applying what he decided there, the
hash-chained audit log, and what the review changes in the report and the planner flags.

SYNTHETIC data only (prompt section 14): the example findings of tmjmri.examples, and reviews
invented here (reviewer "Dr Synthetic", every comment marked synthetic).
"""

from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import html
import json
import re

import pytest

from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri.cli import main as cli_main
from tmjmri.report import (ReportRefused, build_document, draft_reasons, fill_report_text, findings_digest,
                           load_glossary, report_html, report_text, review_errors, reviewable_items, write_report)
from tmjmri.report.document import REVIEW_ITEMS
from tmjmri.report.render import csp_hash
from tmjmri.report.review import (ReviewInvalid, ReviewRefused, apply_review, derive_review, read_audit_log,
                                  result_digest, verify_review)
from tmjmri.report.review_page import (PHI_PATTERNS, build_review_page, looks_like_patient_data, review_page)
from tmjmri.schemas import load_schema, validation_errors

GLOSSARY = load_glossary()
NOW = _dt.datetime(2026, 11, 12, 21, 0, tzinfo=_dt.timezone.utc)
REVIEWER = "Dr Synthetic"
EXAMPLE = EX.build_examples()["tmj_findings"]
FLAGS = ("ddwor", "djd", "resorption_suspected", "effusion_frank", "effusion_present")


@pytest.fixture()
def findings():
    return copy.deepcopy(EXAMPLE)


def _at(seq: int) -> str:
    return (NOW + _dt.timedelta(seconds=seq)).isoformat().replace("+00:00", "Z")


def item(joint, name, decision="accepted", comment=None):
    return {"type": "item", "joint": joint, "item": name, "decision": decision, "comment": comment}


def review(findings, *events):
    """A review file as the page saves it (SYNTHETIC): opened, the events, saved."""
    evs = [{"type": "opened"}, *events, {"type": "saved"}]
    return {"kind": "tmj_review", "format": "0.1.0", "findings_sha256": findings_digest(findings),
            "pseudo_id": findings["study"]["pseudo_id"],
            "events": [{"seq": i, "at": _at(i), **e} for i, e in enumerate(evs, 1)]}


def every_item(findings, rejected=(), wrong_side=(), reviewer=REVIEWER):
    """A decision on every item: accepted, except the rejected ones (with a synthetic comment)."""
    evs = []
    for j in findings["joints"]:
        for name in reviewable_items(j):
            if (j["side"], name) in rejected or (name == "laterality" and j["side"] in wrong_side):
                evs.append(item(j["side"], name, "rejected", f"synthetic: {name} is not right"))
            else:
                evs.append(item(j["side"], name))
    if reviewer:
        evs.append({"type": "reviewer", "name": reviewer})
    return evs


def _page_data(page: str) -> dict:
    return json.loads(re.search(r'<script type="application/json" id="rv-data">(.*?)</script>', page, re.S).group(1))


# ---------------------------------------------------------------- what the clinician decides on

def test_the_clinician_decides_on_the_side_every_implemented_item_and_the_summaries(findings):
    R, L = findings["joints"]
    assert reviewable_items(R) == ["laterality", "disc_closed", "disc_open", "direction", "condyle_mobility",
                                   "effusion", "condyle_fossa_position", "dc_tmd_candidates",
                                   "radiologist_reading_recommended"]
    assert reviewable_items(L) == ["laterality", "disc_closed", "disc_open", "direction", "condyle_mobility",
                                   "effusion", "bone_marrow", "osseous", "dc_tmd_candidates",
                                   "radiologist_reading_recommended"]
    in_findings = load_schema("findings")["properties"]["review"]["properties"]["items"]["items"]["properties"]
    in_events = load_schema("review")["properties"]["events"]["items"]["properties"]
    assert in_findings["item"]["enum"] == in_events["item"]["enum"] == list(REVIEW_ITEMS)
    assert in_findings["decision"]["enum"] == ["accepted", "rejected"]


def test_the_review_file_has_its_schema(findings):
    doc = review(findings, *every_item(findings), {"type": "analysis", "decision": "rejected", "comment": "synthetic"},
                 {"type": "analysis", "decision": "reopened", "comment": None}, item("R", "effusion", "cleared"))
    assert validation_errors("review", doc) == []

    def broken(change):
        bad = copy.deepcopy(doc)
        change(bad)
        return validation_errors("review", bad)

    assert broken(lambda d: d.update(kind="other"))
    assert broken(lambda d: d.update(findings_sha256="not a digest"))
    assert broken(lambda d: d.update(extra=1))
    assert broken(lambda d: d["events"][1].pop("decision"))                    # an item without a decision
    assert broken(lambda d: d["events"][1].update(decision="reopened"))        # not a decision on an item
    assert broken(lambda d: d["events"][1].update(type="side", confirmed=True))
    analysis = next(i for i, e in enumerate(doc["events"]) if e["type"] == "analysis")
    assert broken(lambda d: d["events"][analysis].update(decision="accepted"))  # analysis: rejected or reopened
    assert broken(lambda d: d["events"][-1].pop("at"))
    assert broken(lambda d: d.update(events=[]))


# ---------------------------------------------------------------- deriving the review

def test_the_last_decision_on_an_item_stands(findings):
    doc = review(findings, item("L", "osseous", "rejected", "synthetic: x"), item("R", "disc_closed"),
                 item("R", "disc_closed", "rejected", "synthetic: wrong slice"), item("R", "effusion"),
                 item("R", "effusion", "cleared"), item("L", "osseous", "accepted", "synthetic: fine after all"))
    out = derive_review(findings, doc)
    assert out["review"]["items"] == [
        {"joint": "R", "item": "disc_closed", "decision": "rejected", "comment": "synthetic: wrong slice"},
        {"joint": "L", "item": "osseous", "decision": "accepted", "comment": "synthetic: fine after all"}]
    assert out["review"]["status"] == "pending" and out["review"]["reviewed_at"] == doc["events"][-2]["at"]
    assert findings["review"]["items"] == []                                    # the input is left as it was


def test_the_status_follows_the_decisions(findings):
    def result(*events):
        return derive_review(findings, review(findings, *events))["review"]

    everything = every_item(findings)
    assert result(*everything)["status"] == "accepted"
    assert result(*every_item(findings, reviewer=None))["status"] == "pending"       # nobody named
    assert result(*every_item(findings, reviewer="   "))["reviewer"] is None
    assert result(*everything[1:])["status"] == "pending"                            # one item undecided
    assert result(*every_item(findings, rejected={("L", "effusion")}))["status"] == "edited"
    rejected = result(*everything, {"type": "analysis", "decision": "rejected", "comment": "synthetic: wrong study"})
    assert (rejected["status"], rejected["comment"]) == ("rejected", "synthetic: wrong study")
    withdrawn = result(*everything, {"type": "analysis", "decision": "rejected", "comment": "synthetic"},
                       {"type": "analysis", "decision": "reopened", "comment": None})
    assert (withdrawn["status"], withdrawn["comment"]) == ("accepted", None)
    wrong_side = result(*every_item(findings, wrong_side={"L"}))
    assert (wrong_side["status"], wrong_side["comment"]) == ("rejected", None)
    # a rejection applied earlier stands until it is withdrawn
    earlier = derive_review(findings, review(findings, {"type": "analysis", "decision": "rejected",
                                                        "comment": "synthetic"}))
    assert derive_review(earlier, review(earlier, *everything))["review"]["status"] == "rejected"


def test_the_side_flag_follows_the_side_decision(findings):
    out = derive_review(findings, review(findings, item("R", "laterality")))
    R, L = out["joints"]
    assert R["laterality_confirmed"] and "laterality_not_confirmed" not in R["review_reasons"]
    assert R["needs_review"] == bool(R["review_reasons"])
    assert not L["laterality_confirmed"] and "laterality_not_confirmed" in L["review_reasons"] and L["needs_review"]
    again = derive_review(out, review(out, item("R", "laterality", "cleared")))
    assert not again["joints"][0]["laterality_confirmed"]
    assert again["joints"][0]["review_reasons"] == findings["joints"][0]["review_reasons"]
    assert again["joints"][0]["needs_review"] == findings["joints"][0]["needs_review"]
    assert review_errors(out) == review_errors(again) == []


@pytest.mark.parametrize("event, message", [
    (item("R", "morphology"), "not an item the clinician decides on"),               # not implemented
    (item("R", "osseous", "rejected", "synthetic"), "not an item the clinician decides on"),
    (item("R", "disc_closed", "rejected"), "has no comment"),
    (item("R", "disc_closed", "rejected", "   "), "has no comment"),
    ({"type": "analysis", "decision": "rejected"}, "rejection of the analysis has no comment"),
    (item("R", "disc_closed", "accepted", "synthetic: compare with the study of 12.03.2091"), "patient data"),
    (item("R", "disc_closed", "accepted", "synthetic: 2091-03-12"), "patient data"),
    (item("R", "disc_closed", "accepted", "synthetic: ask someone@example.org"), "patient data"),
    (item("R", "disc_closed", "accepted", "synthetic: record 1234567"), "patient data"),
    (item("R", "disc_closed", "accepted", "synthetic: call +000 00 000 00 00"), "patient data"),
    ({"type": "analysis", "decision": "rejected", "comment": "synthetic: born 01/02/2090"}, "patient data"),
])
def test_a_review_says_nothing_it_cannot(findings, event, message):
    with pytest.raises(ReviewInvalid, match=message):
        derive_review(findings, review(findings, event))


def test_events_in_order_with_their_time_and_joints_the_findings_hold(findings):
    doc = review(findings, item("R", "disc_closed"))
    doc["events"][1]["seq"] = 5
    with pytest.raises(ReviewInvalid, match="numbered"):
        derive_review(findings, doc)
    for when in ("yesterday", "2026-11-12T20:00:00"):
        doc = review(findings, item("R", "disc_closed"))
        doc["events"][1]["at"] = when
        with pytest.raises(ReviewInvalid, match="'at'"):
            derive_review(findings, doc)
    one = copy.deepcopy(findings)
    one["joints"] = one["joints"][:1]
    with pytest.raises(ReviewInvalid, match="no joint L"):
        derive_review(one, review(one, item("L", "disc_closed")))


def test_the_patient_data_screen_lets_clinical_comments_through():
    for text in ("synthetic: кут 35,5° на зрізі 12, зрізи 4–6", "synthetic: 1.5 mm, PD-07, RR-02", "synthetic: 2.5-3.0 мм",
                 "synthetic: index -20 %", None, ""):
        assert not looks_like_patient_data(text), text
    for text in ("12.03.91", "03/12/2091", "2091-03-12", "a@b.org", "ID 123456", "000 000 00 00"):
        assert looks_like_patient_data(text), text


# ---------------------------------------------------------------- applying, the audit log

def test_a_review_belongs_to_the_findings_it_was_made_on(findings, tmp_path):
    doc = review(findings, *every_item(findings))
    changed = copy.deepcopy(findings)
    changed["joints"][0]["disc_closed"]["confidence"] = 0.5
    with pytest.raises(ReviewRefused, match="other findings"):
        apply_review(changed, doc, tmp_path / "out", now=NOW)
    other = copy.deepcopy(doc)
    other["pseudo_id"] = "SYNTH0002"
    with pytest.raises(ReviewRefused, match="another study"):
        apply_review(findings, other, tmp_path / "out", now=NOW)
    assert not (tmp_path / "out").exists()
    unrendered = copy.deepcopy(findings)
    unrendered["report_text"] = {"uk": None, "en": None}                  # the report text is not in the digest
    assert findings_digest(unrendered) == doc["findings_sha256"]


def test_applying_writes_the_findings_flags_reports_and_the_log(findings, tmp_path):
    out = tmp_path / "out"
    doc = review(findings, *every_item(findings, rejected={("L", "disc_closed")}))
    raw = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    done = apply_review(findings, doc, out, review_bytes=raw, now=NOW)
    assert done.status == "edited"
    assert sorted(p.name for p in out.iterdir()) == ["audit-log.jsonl", "report.en.html", "report.uk.html",
                                                     "tmj_findings.json", "tmj_flags.json"]
    written = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    assert validation_errors("findings", written) == [] and review_errors(written) == []
    assert draft_reasons(written) == []                        # complete, named, every side confirmed: final
    assert written["review"]["audit"] == {"log": "audit-log.jsonl", "head_sha256": done.head}
    assert written["report_text"]["uk"] == report_text(written, "uk")
    assert (out / "report.uk.html").read_text(encoding="utf-8") == report_html(written, "uk")
    log = read_audit_log(out / "audit-log.jsonl")
    assert [e["event"] for e in log.entries[:-1]] == doc["events"]
    assert log.entries[-1]["event"] == {"type": "applied", "status": "edited", "reviewer": REVIEWER,
                                        "review_sha256": hashlib.sha256(raw).hexdigest(),
                                        "result_findings_sha256": result_digest(written)}
    assert {e["findings_sha256"] for e in log.entries} == {findings_digest(findings)}
    assert {e["logged_at"] for e in log.entries} == {"2026-11-12T21:00:00+00:00"}
    assert log.head == done.head == verify_review(written, out / "audit-log.jsonl")
    flags = json.loads((out / "tmj_flags.json").read_text(encoding="utf-8"))
    assert validation_errors("flags", flags) == []
    assert flags["review_status"] == "edited" and flags["source"]["findings_ref"] == f"sha256:{findings_digest(written)}"


def test_a_second_review_continues_the_log_and_rebuilds_the_review_pages(findings, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "review.en.html").write_text(build_review_page(findings, "en"), encoding="utf-8")
    first = apply_review(findings, review(findings, item("R", "laterality")), out, now=NOW)
    assert first.status == "pending"
    reviewed = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    page = (out / "review.en.html").read_text(encoding="utf-8")
    assert _page_data(page)["findings_sha256"] == findings_digest(reviewed)
    assert _page_data(page)["decisions"] == {"R:laterality": {"decision": "accepted", "comment": None}}
    second = apply_review(reviewed, review(reviewed, *every_item(reviewed)[1:]), out, now=NOW)
    assert second.status == "accepted"
    log = read_audit_log(out / "audit-log.jsonl")
    assert [e["seq"] for e in log.entries] == list(range(1, len(log.entries) + 1))
    assert [e["event"]["type"] for e in log.entries].count("applied") == 2
    assert len(log.entries) == 4 + len(every_item(reviewed)) + 2       # opened, item, saved, applied; then the rest
    final = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    assert verify_review(final, out / "audit-log.jsonl") == second.head
    assert _page_data((out / "review.en.html").read_text(encoding="utf-8"))["findings_sha256"] == findings_digest(final)


def test_a_changed_or_foreign_audit_log_stops_the_review(findings, tmp_path):
    out = tmp_path / "out"
    apply_review(findings, review(findings, item("R", "laterality")), out, now=NOW)
    reviewed = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    log = out / "audit-log.jsonl"
    good = log.read_text(encoding="utf-8")
    lines = good.splitlines()

    def refused(text, match, f=reviewed):
        log.write_text(text, encoding="utf-8")
        before = {p.name: p.read_bytes() for p in out.iterdir()}
        with pytest.raises(ReviewRefused, match=match):
            apply_review(f, review(f, item("L", "laterality")), out, now=NOW)
        assert {p.name: p.read_bytes() for p in out.iterdir()} == before        # nothing written

    first = json.loads(lines[0])
    first["event"]["at"] = "2026-11-12T19:00:00Z"
    edited = json.dumps(first, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    refused("\n".join([edited] + lines[1:]) + "\n", "chain breaks at entry 2")    # an entry changed
    refused("\n".join(lines[1:]) + "\n", "chain breaks at entry 1")               # the first removed
    refused("\n".join(lines[:-1]) + "\n", "does not end where")                   # the last removed
    refused(good[:-1], "incomplete")
    refused(good.replace(":", ": ", 1), "not as it was written")
    refused("", "missing or empty")
    log.write_text(good, encoding="utf-8")
    tampered = copy.deepcopy(reviewed)
    tampered["joints"][1]["effusion"]["rdc_tmd"] = "absent"                      # findings changed after the review
    refused(good, "changed after the last review", tampered)
    with pytest.raises(ReviewRefused, match="already holds a review history"):   # findings that name no log
        apply_review(findings, review(findings, item("R", "laterality")), out, now=NOW)
    with pytest.raises(ReviewRefused, match="name no audit log"):
        verify_review(findings, log)
    assert verify_review(reviewed, log) == read_audit_log(log).head
    with pytest.raises(ReviewInvalid, match="file name may hold only"):     # the name goes into the findings
        apply_review(findings, review(findings, item("R", "laterality")), tmp_path / "o",
                     log=tmp_path / "audit log.jsonl", now=NOW)
    assert not (tmp_path / "o").exists() and not (tmp_path / "audit log.jsonl").exists()


def test_a_rejected_analysis_keeps_no_report(findings, tmp_path):
    out = tmp_path / "out"
    write_report(findings, out)                                   # the pages of the findings before the review
    (out / "review.uk.html").write_text(build_review_page(findings, "uk"), encoding="utf-8")
    doc = review(findings, item("R", "laterality"),
                 {"type": "analysis", "decision": "rejected", "comment": "synthetic: not this study"})
    done = apply_review(findings, doc, out, now=NOW)
    assert done.status == "rejected" and sorted(p.name for p in done.removed) == ["report.en.html", "report.uk.html"]
    assert sorted(p.name for p in out.iterdir()) == ["audit-log.jsonl", "review.uk.html", "tmj_findings.json",
                                                     "tmj_flags.json"]
    written = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    assert written["report_text"] == {"uk": None, "en": None}
    assert written["review"]["comment"] == "synthetic: not this study"
    with pytest.raises(ReportRefused):
        report_text(written, "uk")
    flags = json.loads((out / "tmj_flags.json").read_text(encoding="utf-8"))
    assert flags["review_status"] == "rejected"
    assert {(j[k]["value"], j[k]["basis"]) for j in flags["joints"] for k in FLAGS} == {(None, "rejected_by_clinician")}
    page = (out / "review.uk.html").read_text(encoding="utf-8")
    assert _page_data(page)["analysis"] == {"rejected": True, "comment": "synthetic: not this study"}
    assert GLOSSARY.get("viewer.draft_rejected").uk.upper()[:20] in page.upper()
    again = apply_review(written, review(written, {"type": "analysis", "decision": "reopened", "comment": None}), out,
                         now=NOW)
    assert again.status == "pending" and (out / "report.uk.html").exists()


def test_a_side_found_wrong_rejects_the_analysis(findings, tmp_path):
    done = apply_review(findings, review(findings, *every_item(findings, wrong_side={"L"})), tmp_path / "out", now=NOW)
    reviewed = done.findings
    assert done.status == "rejected" and reviewed["review"]["comment"] is None
    assert reviewed["joints"][1]["laterality_confirmed"] is False and reviewed["joints"][0]["laterality_confirmed"]
    assert {"joint": "L", "item": "laterality", "decision": "rejected",
            "comment": "synthetic: laterality is not right"} in reviewed["review"]["items"]
    with pytest.raises(ReportRefused):
        report_text(reviewed, "uk")
    assert not (tmp_path / "out" / "report.uk.html").exists()


# ---------------------------------------------------------------- the report and the flags

def test_the_report_shows_every_decision(findings, tmp_path):
    rejected = {("L", "disc_closed"), ("R", "dc_tmd_candidates")}
    events = every_item(findings, rejected=rejected)
    events[events.index(item("L", "effusion"))] = item("L", "effusion", "accepted", "synthetic <b>bold</b> & note")
    done = apply_review(findings, review(findings, *events), tmp_path / "out", now=NOW)
    reviewed = done.findings
    uk, en = reviewed["report_text"]["uk"], reviewed["report_text"]["en"]
    assert "Рішення лікаря: відхилено; коментар: synthetic: disc_closed is not right" in uk
    assert "Clinician's decision: rejected; comment: synthetic: disc_closed is not right" in en
    assert "    Рішення лікаря: відхилено; коментар: synthetic: dc_tmd_candidates is not right" in uk
    not_implemented = sum(j[b]["status"] == "not_implemented" for j in reviewed["joints"]
                          for b in ("disc_closed", "disc_open", "direction", "morphology", "condyle_mobility",
                                    "effusion", "bone_marrow", "osseous", "retrodiscal", "condyle_fossa_position",
                                    "lateral_pterygoid"))
    assert uk.count("Рішення лікаря: —") == not_implemented == 9
    assert uk.count("Рішення лікаря: прийнято") == sum(len(reviewable_items(j)) - 1 for j in reviewed["joints"]) - 2
    assert f"Час останнього рішення: {reviewed['review']['reviewed_at']}" in uk
    assert f"Журнал аудиту: audit-log.jsonl, SHA-256 останнього запису: {done.head}" in uk
    assert "!! ЧЕРНЕТКА" not in uk and "Статус перегляду: змінено лікарем" in uk
    page = (tmp_path / "out" / "report.uk.html").read_text(encoding="utf-8")
    assert "synthetic &lt;b&gt;bold&lt;/b&gt; &amp; note" in page and "<b>bold</b>" not in page


def test_review_errors_catch_what_the_schema_cannot(findings, tmp_path):
    final = derive_review(findings, review(findings, *every_item(findings)))
    assert final["review"]["status"] == "accepted" and review_errors(final) == []

    def errors(change):
        f = copy.deepcopy(final)
        change(f)
        assert validation_errors("findings", f) == []
        return " | ".join(review_errors(f))

    def decision(f, joint, name, **kw):
        next(d for d in f["review"]["items"] if (d["joint"], d["item"]) == (joint, name)).update(kw)

    assert "two decisions" in errors(lambda f: f["review"]["items"].append(dict(f["review"]["items"][0])))
    assert "no such joint" in errors(lambda f: f.update(joints=f["joints"][:1]))
    assert "does not implement" in errors(lambda f: f["review"]["items"].append(
        {"joint": "R", "item": "morphology", "decision": "accepted", "comment": None}))
    assert "without the clinician's comment" in errors(
        lambda f: (decision(f, "R", "effusion", decision="rejected"), f["review"].update(status="edited")))
    assert "laterality_confirmed is false" in errors(lambda f: f["joints"][0].update(laterality_confirmed=False))
    assert "side found wrong" in errors(lambda f: (decision(f, "R", "laterality", decision="rejected", comment="s"),
                                                   f["joints"][0].update(laterality_confirmed=False)))
    assert "without the clinician's reason" in errors(lambda f: f["review"].update(status="rejected"))
    assert "is not rejected" in errors(lambda f: f["review"].update(comment="synthetic"))
    assert "accepted with a rejected item" in errors(lambda f: decision(f, "L", "effusion", decision="rejected",
                                                                        comment="synthetic"))
    assert "edited without" in errors(lambda f: f["review"].update(status="edited"))
    bad = copy.deepcopy(final)
    bad["joints"][0]["laterality_confirmed"] = False
    with pytest.raises(ValueError, match="contradicts itself"):
        write_report(bad, tmp_path / "r")
    with pytest.raises(ReviewInvalid, match="contradicts itself"):
        apply_review(bad, review(bad, item("R", "laterality")), tmp_path / "o", now=NOW)
    assert not (tmp_path / "r").exists() and not (tmp_path / "o").exists()


def test_flags_follow_the_review(findings):
    base = A.flags_from_findings(findings, now=NOW)
    assert base["schema_version"] == "0.5.0" and base["review_status"] == "pending" and not validation_errors("flags", base)
    assert set(A.FLAG_ITEMS) == set(FLAGS)
    for name, nulled in [("disc_closed", {"ddwor"}), ("disc_open", {"ddwor"}), ("dc_tmd_candidates", {"ddwor", "djd"}),
                         ("osseous", {"djd", "resorption_suspected"}),
                         ("effusion", {"effusion_frank", "effusion_present"}), ("direction", set()),
                         ("radiologist_reading_recommended", set())]:
        reviewed = derive_review(findings, review(findings, item("L", name, "rejected", "synthetic")))
        flags = A.flags_from_findings(reviewed, now=NOW)
        assert not validation_errors("flags", flags)
        assert flags["joints"][0] == {**base["joints"][0]}                      # the other joint is untouched
        for flag in FLAGS:
            got, was = flags["joints"][1][flag], base["joints"][1][flag]
            if flag in nulled:
                assert (got["value"], got["basis"]) == (None, "rejected_by_clinician"), (name, flag)
                assert was["value"] is not None or was["basis"] != "rejected_by_clinician"
            else:
                assert got == was, (name, flag)
    rejected = derive_review(findings, review(findings, {"type": "analysis", "decision": "rejected",
                                                         "comment": "synthetic"}))
    flags = A.flags_from_findings(rejected, now=NOW)
    assert flags["review_status"] == "rejected"
    assert {(j[k]["value"], j[k]["basis"]) for j in flags["joints"] for k in FLAGS} == {(None, "rejected_by_clinician")}
    confirmed = derive_review(findings, review(findings, item("R", "laterality")))
    assert [j["laterality_confirmed"] for j in A.flags_from_findings(confirmed, now=NOW)["joints"]] == [True, False]


# ---------------------------------------------------------------- the page

def test_the_review_page_holds_one_control_per_item_and_none_for_several(findings):
    page = build_review_page(findings, "uk")
    controls = re.findall(r'<div class="rv" data-kind="(item|side)" data-joint="([LR])" data-item="([a-z_]+)"', page)
    assert sorted((j, i) for _, j, i in controls) == sorted(
        (j["side"], it) for j in findings["joints"] for it in reviewable_items(j))
    assert [(k, i) for k, _, i in controls if k == "side"] == [("side", "laterality")] * 2
    assert page.count('class="rv-accept"') == len(controls) == 19
    side = re.search(r"<dt>Бік підтверджено лікарем</dt><dd>(.*?)<div class=\"rv\"", page).group(1)
    assert side == ""                         # the control shows his decision, not the flag it will set
    bar = page[page.index('<div class="rv-bar">'):page.index("<main>")]
    assert "rv-accept" not in bar and GLOSSARY.get("viewer.accept").uk not in bar     # nothing accepts several items
    intro = html.escape(GLOSSARY.get("viewer.intro").uk)
    assert page.index(intro) < page.index(html.escape(GLOSSARY.get("ui.section_notices").uk))
    assert html.escape(GLOSSARY.get("viewer.no_patient_data").uk) in page


def test_the_review_page_is_self_contained_and_runs_only_its_own_script(findings):
    page = build_review_page(findings, "uk")
    policy = html.unescape(re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', page).group(1))
    script = re.search(r"<script>(.*?)</script>", page, re.S).group(1)
    style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
    assert policy == (f"default-src 'none'; style-src {csp_hash(style)}; img-src data:; script-src {csp_hash(script)}; "
                      "base-uri 'none'; form-action 'none'")
    assert page.count("<script>") == 1 and "http://" not in page and "https://" not in page
    assert " src=" not in page and "<link" not in page and "<iframe" not in page
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "Function(", "fetch(",
                   "XMLHttpRequest", "localStorage", "sessionStorage", "indexedDB"):
        assert unsafe not in script, unsafe
    data = _page_data(page)
    assert data["findings_sha256"] == findings_digest(findings) and data["format"] == "0.1.0"
    assert data["pseudo_id"] == "SYNTH0001" and data["phi_patterns"] == [p.pattern for p in PHI_PATTERNS]
    hostile = derive_review(findings, review(findings, item("R", "disc_closed", "rejected",
                                                            "synthetic </script><b>x</b> & more")))
    page = build_review_page(hostile, "uk")
    assert "</script><b>" not in page and "<b>x</b>" not in page
    assert _page_data(page)["decisions"]["R:disc_closed"]["comment"] == "synthetic </script><b>x</b> & more"
    report = report_html(findings, "uk")
    rpolicy = html.unescape(re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', report).group(1))
    rstyle = re.search(r"<style>(.*?)</style>", report, re.S).group(1)
    assert rpolicy == f"default-src 'none'; style-src {csp_hash(rstyle)}; img-src data:; base-uri 'none'; form-action 'none'"
    assert "<script" not in report


IMAGE_WORDS = {"ui.image_convention", "ui.image_missing", "ui.image_altered", "ui.image_alt"}   # ADR-0023


def test_the_glossary_names_every_word_of_the_review_and_proposes_only_them(findings, tmp_path):
    review_words = {k for k in GLOSSARY.entries if k.startswith("viewer.")} | {
        "ui.col_decision", "ui.decision_comment", "ui.draft_items_without_decision", "ui.audit_ref",
        "field.review.reviewed_at", "field.review.comment", "field.review.audit"}
    image_words = IMAGE_WORDS | {k for k in GLOSSARY.entries if k.startswith("value.evidence_item.overlay.")}
    verbatim = {"viewer.accept", "viewer.reject", "viewer.comment", "field.review.audit"}
    verbatim_images = {"value.evidence_item.overlay.points.name." + n
                       for n in ("condyle_centre", "condyle_apex", "fossa_roof", "eminence_apex")}
    assert set(GLOSSARY.proposed()) == (review_words - verbatim) | (image_words - verbatim_images)
    review_proposed = review_words - verbatim
    assert {k: (GLOSSARY.get(k).src, GLOSSARY.get(k).ref) for k in verbatim} == {k: ("prompt", "prompt §7.9")
                                                                                 for k in verbatim}
    # every proposed term is shown somewhere (none would be approved for nothing), and the pages
    # in both languages name every word they need
    shown: set[str] = set()
    reviewed = apply_review(findings, review(findings, *every_item(findings, rejected={("L", "effusion")})),
                            tmp_path / "out", now=NOW).findings
    rejected = derive_review(findings, review(findings, {"type": "analysis", "decision": "rejected",
                                                         "comment": "synthetic"}))
    undecided = copy.deepcopy(reviewed)
    undecided["review"]["items"] = [d for d in undecided["review"]["items"] if d["item"] != "effusion"]
    undecided["review"]["status"] = "accepted"
    for lang in ("uk", "en"):
        for f in (findings, reviewed, rejected):
            shown |= set(review_page(f, lang)[1].proposed_terms)
        for f in (findings, reviewed, undecided):
            shown |= set(build_document(f, lang, GLOSSARY).proposed_terms)
    assert shown == review_proposed                     # the image words: test_key_images


# ---------------------------------------------------------------- the commands

def test_the_review_commands_write_what_they_must_and_refuse_what_they_must(findings, tmp_path):
    src = tmp_path / "f.json"
    src.write_text(json.dumps(findings, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "study"
    assert cli_main(["review-page", str(src), "--out", str(out)]) == 0
    assert cli_main(["review-page", str(src), "--out", str(out), "--lang", "en"]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["review.en.html", "review.uk.html"]
    rv = tmp_path / "r.json"
    rv.write_text(json.dumps(review(findings, *every_item(findings)), ensure_ascii=False), encoding="utf-8")
    assert cli_main(["validate", "review", str(rv)]) == 0
    assert cli_main(["review-apply", str(src), str(rv), "--out", str(out)]) == 0
    reviewed = out / "tmj_findings.json"
    assert cli_main(["review-verify", str(reviewed)]) == 0
    assert cli_main(["report", str(reviewed), "--out", str(tmp_path / "again")]) == 0
    assert cli_main(["review-apply", str(src), str(rv), "--out", str(out)]) == 5        # the log holds a history
    assert cli_main(["review-apply", str(reviewed), str(rv), "--out", str(out)]) == 5   # made on other findings
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**json.loads(rv.read_text(encoding="utf-8")), "kind": "x"}), encoding="utf-8")
    assert cli_main(["review-apply", str(reviewed), str(bad), "--out", str(out)]) == 1
    assert cli_main(["review-apply", str(src), str(rv), "--out", str(tmp_path / "o3"),
                     "--log", str(tmp_path / "bad name.jsonl")]) == 1                 # its name goes into the findings
    cloud = tmp_path / "cloud"
    assert cli_main(["dataset", "cloud-init", str(cloud)]) == 0
    assert cli_main(["review-page", str(src), "--out", str(cloud / "x")]) == 5
    assert cli_main(["review-apply", str(src), str(rv), "--out", str(tmp_path / "o2"),
                     "--log", str(cloud / "audit-log.jsonl")]) == 5
    assert not (cloud / "x").exists() and not (cloud / "audit-log.jsonl").exists() and not (tmp_path / "o2").exists()
    log = out / "audit-log.jsonl"
    log.write_text(log.read_text(encoding="utf-8").replace(REVIEWER, "Dr Other"), encoding="utf-8")
    assert cli_main(["review-verify", str(reviewed)]) == 5
    inconsistent = copy.deepcopy(findings)
    inconsistent["joints"][0]["laterality_confirmed"] = True                            # without his decision
    src.write_text(json.dumps(inconsistent, ensure_ascii=False), encoding="utf-8")
    assert cli_main(["review-page", str(src), "--out", str(tmp_path / "o4")]) == 1 and not (tmp_path / "o4").exists()


# ---------------------------------------------------------------- in a browser

def test_the_review_page_works_in_a_browser(findings, tmp_path):
    """The page in Chromium: no request leaves it, a rejection without a comment and a comment
    that looks like patient data are not saved, the saved file applies."""
    sync_api = pytest.importorskip("playwright.sync_api")
    path = tmp_path / "review.uk.html"
    path.write_text(build_review_page(findings, "uk"), encoding="utf-8")
    requests, errors = [], []
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:                                  # pragma: no cover - environment without a browser
            pytest.skip(f"no browser: {exc}")
        page = browser.new_context(accept_downloads=True).new_page()
        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(path.as_uri())
        assert page.text_content("#rv-progress").startswith("Рішень: 0 з 19")
        target = '.rv[data-joint="L"][data-item="disc_closed"]'
        for c in page.query_selector_all(".rv"):
            if c.get_attribute("data-joint") == "L" and c.get_attribute("data-item") == "disc_closed":
                c.query_selector(".rv-reject").click()
            else:
                c.query_selector(".rv-accept").click()
        page.fill("#rv-reviewer", REVIEWER)
        page.press("#rv-reviewer", "Tab")
        page.click("#rv-save")
        assert page.text_content("#rv-message").startswith("Не збережено")
        assert page.is_visible(f"{target} .rv-error")
        page.fill(f"{target} textarea", "synthetic: compare 12.03.2025")
        page.click("#rv-save")
        assert GLOSSARY.get("viewer.phi_suspect").uk in page.text_content("#rv-message")
        # read in NFKC form and lower case, as in Python (audit of 2026-11-18, P3-07; review C-23)
        for comment in ("synthetic: Картка １２３４５", "synthetic: 12 БЕРЕЗНЯ", "synthetic: 2090 р.н."):
            page.evaluate("document.getElementById('rv-message').textContent = ''")
            page.fill(f"{target} textarea", comment)
            page.click("#rv-save")
            assert GLOSSARY.get("viewer.phi_suspect").uk in page.text_content("#rv-message"), comment
        page.fill(f"{target} textarea", "synthetic: the angle is on the wrong slice")
        assert "змінено лікарем" in page.text_content("#rv-progress")
        with page.expect_download() as info:
            page.click("#rv-save")
        download = info.value
        saved = tmp_path / download.suggested_filename
        download.save_as(saved)
        assert page.text_content("#rv-message").startswith("Збережено у файл")
        browser.close()
    assert requests == [path.as_uri()] and errors == []
    assert re.fullmatch(rf"tmj-review-{findings_digest(findings)[:8]}-\d{{8}}T\d{{6}}Z\.json", saved.name)
    doc = json.loads(saved.read_text(encoding="utf-8"))
    assert validation_errors("review", doc) == []
    assert not any("12.03.2025" in (e.get("comment") or "") for e in doc["events"])      # never recorded
    assert [e["type"] for e in doc["events"]][0] == "opened" and doc["events"][-1]["type"] == "saved"
    done = apply_review(findings, doc, tmp_path / "out", review_bytes=saved.read_bytes(), now=NOW)
    assert done.status == "edited"
    assert {"joint": "L", "item": "disc_closed", "decision": "rejected",
            "comment": "synthetic: the angle is on the wrong slice"} in done.findings["review"]["items"]


def test_the_examples_carry_the_review_pages():
    rendered = fill_report_text(EXAMPLE)
    assert rendered["report_text"] == EXAMPLE["report_text"]
    page = (EX.Path(__file__).resolve().parents[1] / "examples" / "tmj_review.synthetic.uk.html").read_text(
        encoding="utf-8")
    assert _page_data(page)["findings_sha256"] == findings_digest(EXAMPLE)
    assert GLOSSARY.get("ui.banner_synthetic").uk in page
