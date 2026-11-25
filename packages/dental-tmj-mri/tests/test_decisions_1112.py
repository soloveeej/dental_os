"""Decisions of 2026-11-12 (ADR-0021): the report glossary approved («заднє потовщення» for the
posterior band); the draft rule of the report confirmed (assumption 39); and the rule traces
of the categories that come from criterion functions, so every reported category names its
rule (gate of stage R).

SYNTHETIC inputs only (prompt section 14): the example joints of tmjmri.examples.
"""

from __future__ import annotations

import copy
import re
from dataclasses import replace
from importlib import resources

import yaml

from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri.report import build_document, draft_reasons, load_glossary, report_text
from tmjmri.rules import RuleSet, criteria, load_rules
from tmjmri.schemas import validation_errors

RULES = load_rules()
GLOSSARY = load_glossary()
BLOCKS = ("disc_closed", "disc_open", "direction", "morphology", "condyle_mobility", "effusion", "bone_marrow",
          "osseous", "retrodiscal", "condyle_fossa_position", "lateral_pterygoid")


def _flat(s: str) -> str:
    return " ".join(s.split())


def _every_item_assessed():
    """The left example joint with every item the assembler can assess: osseous changes graded
    on CBCT, the joint spaces measured, the marrow and effusion read."""
    j = EX.synthetic_ddwor_left()
    return replace(j, modality="CBCT",
                   osseous_findings=[{"type": "osteophyte", "location": "condyle", "size_mm": 2.5,
                                      "visible_in_two_orientations": True, "merged_with_erosion": False,
                                      "evidence_ref": None}],
                   joint_spaces=[A.JointSpace("central", anterior_mm=3.0, posterior_mm=2.0)])


def test_the_approved_terms_keep_their_approval_and_the_posterior_band_term():
    """The approval of 2026-11-12 stays with the 0.1.0 terms; the words added since (the review,
    ADR-0022) are proposed and make the glossary a draft again (test_review checks which)."""
    assert GLOSSARY.approvals == [{"version": "0.1.0", "date": "2026-11-12", "ref": "decision 2026-11-12, item 1"}]
    ours = [e for e in GLOSSARY.entries.values() if e.src == "approved"]
    assert len(ours) == 353 and {e.ref for e in ours} == {"decision 2026-11-12, item 1"}
    assert GLOSSARY.status == "draft" and GLOSSARY.version == "0.3.0"
    words = " ".join(e.uk for e in GLOSSARY.entries.values())
    assert "заднього потовщення" in GLOSSARY.get("ui.pb_angle").uk
    assert "задній край" not in words and "заднього краю" not in words


def test_reports_keep_the_draft_rule_and_count_only_the_terms_they_show():
    findings = EX.build_examples()["tmj_findings"]
    for lang in ("uk", "en"):
        doc = build_document(findings, lang, GLOSSARY)
        assert doc.draft                                   # pending review, sides not confirmed
        assert doc.proposed_terms == ["ui.col_decision"]  # the one new word a pending report shows
    assert "Глосарій 0.3.0 (чернетка, не затверджена лікарем)" in findings["report_text"]["uk"]
    assert "(запропонованих нами термінів: 1)" in findings["report_text"]["uk"]
    assert [c for c, _ in draft_reasons(findings)] == ["review_status", "no_reviewer", "side_unconfirmed"]


def test_every_assessed_item_and_the_routing_name_their_rules():
    joints = EX.build_examples()["tmj_findings"]["joints"] + [A.assemble_joint(_every_item_assessed(), RULES)]
    seen = set()
    for j in joints:
        for name in BLOCKS:
            if j[name]["status"] == "assessed":
                seen.add(name)
                assert j[name]["rule_trace"], f"{j['side']} {name}: a category without its rule"
        assert [t["table"] for t in j["routing_trace"]] == ["radiologist_routing"]
    assert {"disc_closed", "disc_open", "direction", "condyle_mobility", "effusion", "bone_marrow", "osseous",
            "condyle_fossa_position"} <= seen


def test_a_criterion_trace_names_the_function_the_parameter_and_its_source():
    right = A.assemble_joint(EX.synthetic_ddwr_right(), RULES)
    [t] = right["condyle_mobility"]["rule_trace"]
    source = _flat(RULES.params["apex_tolerance_mm"]["source"])
    assert (t["table"], t["rule_id"], t["rule_status"]) == ("criterion", "translation_category", "provisional")
    assert t["source"] == f"Clinical definitions 4.6; parameter apex_tolerance_mm: {source}"
    assert t["inputs"] == {"apex_offset_mm": "0.4", "pixel_spacing_mm": "0.5", "tolerance_mm": "1"}
    assert t["outputs"] == {"category": right["condyle_mobility"]["translation_category"]} == {"category": "to_apex"}
    [p] = right["condyle_fossa_position"]["rule_trace"]
    assert (p["rule_id"], p["rule_status"], p["slice_role"]) == ("pullinger", "approved", "central")
    assert p["source"].startswith("Clinical definitions 4.11; parameter pullinger_concentric_limit_pct: Pullinger, Hollender")
    assert p["inputs"] == {"anterior_mm": "2.1", "posterior_mm": "3.4", "limit_pct": "12"}
    assert p["outputs"] == {"index_pct": "23.64", "category": "anterior"}
    full = A.assemble_joint(_every_item_assessed(), RULES)
    assert full["osseous"]["djd_category"] == "djd" and full["osseous"]["djd_grade"] == 2
    [d] = [t for t in full["osseous"]["rule_trace"] if t["table"] == "criterion"]
    assert d["rule_id"] == "djd_grade" and d["source"].startswith("Clinical definitions 4.9; parameter djd_grade2_size_mm: Ahmad")
    assert d["inputs"] == {"graded_features": "1", "largest_mm": "2.5", "erosions_or_pseudocysts": "0",
                           "size_limit_mm": "2", "sizes_missing": "0",            # the last two: review C-12
                           "most_severe_in_two_orientations": "yes"} and d["outputs"] == {"grade": "2"}
    [c] = full["condyle_fossa_position"]["rule_trace"]
    assert c["outputs"] == {"index_pct": "-20", "category": "posterior"}
    findings = A.build_findings(EX.synthetic_study(), [right, full], RULES, now=EX.FIXED_NOW, record_git_sha=False)
    assert findings["schema_version"] == "0.12.0" and validation_errors("findings", findings) == []
    untraced = copy.deepcopy(findings)
    del untraced["joints"][0]["routing_trace"]
    assert validation_errors("findings", untraced)


def test_a_pseudocyst_merged_with_an_erosion_counts_as_that_erosion():
    """«ерозія + кіста, що зливаються, = ерозія» (answers 2026-10-29): one feature, so grade 1."""
    findings = [{"type": "surface_erosion", "location": "condyle", "size_mm": 1.5, "visible_in_two_orientations": True,
                 "merged_with_erosion": False, "evidence_ref": None},
                {"type": "subcortical_pseudocyst", "location": "condyle", "size_mm": 1.0,
                 "visible_in_two_orientations": True, "merged_with_erosion": True, "evidence_ref": None}]
    assert criteria.graded_djd_features(findings) == findings[:1]
    assert criteria.djd_grade(findings, RULES) == (1, [])
    joint = A.assemble_joint(replace(_every_item_assessed(), osseous_findings=findings), RULES)
    [d] = [t for t in joint["osseous"]["rule_trace"] if t["table"] == "criterion"]
    assert d["inputs"]["graded_features"] == "1" and d["outputs"] == {"grade": "1"}


def test_a_translation_without_millimetres_or_tolerance_is_still_traced():
    no_mm = A.assemble_joint(replace(EX.synthetic_ddwr_right(), open_pixel_spacing_mm=None), RULES)
    [t] = no_mm["condyle_mobility"]["rule_trace"]
    assert t["inputs"] == {"apex_offset_mm": "none", "pixel_spacing_mm": "none", "tolerance_mm": "none"}
    assert t["outputs"] == {"category": "not_assessable"}
    raw = yaml.safe_load(resources.files("tmjmri.rules").joinpath("tmj_rules.yaml").read_text(encoding="utf-8"))
    pending = copy.deepcopy(raw)
    pending["params"]["apex_tolerance_mm"].update(value=None, status="pending")
    pending["params"]["apex_tolerance_mm"].pop("provisional")
    joint = A.assemble_joint(EX.synthetic_ddwr_right(), RuleSet(pending))
    [t] = joint["condyle_mobility"]["rule_trace"]
    assert t["inputs"]["tolerance_mm"] == "none" and t["rule_status"] == "provisional"
    assert "param_pending:apex_tolerance_mm" in joint["condyle_mobility"]["reasons"]
    no_open = A.assemble_joint(replace(EX.synthetic_ddwr_right(), open_slices=[]), RULES)
    assert no_open["condyle_mobility"]["rule_trace"] == []              # no criterion ran


def test_the_report_shows_the_new_rules():
    findings = EX.build_examples()["tmj_findings"]
    for lang, word in (("uk", "Правила"), ("en", "Rules")):
        text = report_text(findings, lang)
        label = GLOSSARY.get("field.joint.radiologist_reading_recommended").__dict__[lang]
        lines = [x for x in text.splitlines() if x.startswith(label)]
        assert len(lines) == 2
        for j, line in zip(findings["joints"], lines):              # R first, then L
            routing = j["routing_trace"][0]["rule_id"]
            assert line.endswith(f"{word}: {routing}")
            assert re.search(r"radiologist_routing / " + re.escape(routing), text)
        assert "criterion / translation_category" in text and "criterion / pullinger" in text
    doc = build_document(findings, "uk", GLOSSARY)
    joint = next(s for s in doc.items if getattr(s, "kind", "") == "joint")
    table = next(t for t in joint.items if getattr(t, "caption", None) == GLOSSARY.get("ui.items_caption").uk)
    mobility = next(r for r in table.rows if r[0] == GLOSSARY.get("field.condyle_mobility").uk)
    assert mobility[4] == "translation_category (попереднє)"
