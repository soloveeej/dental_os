"""The page (phase 1b): what is in the case with its statuses, in glossary words, without network."""
from __future__ import annotations

import re

import pytest

from dentalcase import page, synthetic

from test_intake import CLINICIAN, inbox, samples  # noqa: F401  (the inbox fixture)

NETWORK = re.compile(r"https?://|//[a-z0-9.-]+\.[a-z]{2,}|\bsrc\s*=|<link\b|url\(|@import|<script\b", re.I)


@pytest.mark.parametrize("lang", ["uk", "en"])
def test_the_page_opens_without_network_and_shows_everything(full_case, lang):
    text = page.render(full_case, lang=lang, actor=CLINICIAN)
    assert NETWORK.search(text) is None
    for s in full_case["studies"]:
        assert s["study_key"] in text
    for r in full_case["module_results"]:
        assert r["result_id"] in text
    for o in full_case["outputs"]:
        assert page.term(o["output_id"], lang) in text
        if o["assessment"] == "not_assessed":
            assert page.term(o["reason"], lang) in text
    assert page.term("not_validated_notice", lang) in text


def test_every_case_of_the_combinations_renders(tmp_path):
    for i, combo in enumerate(synthetic.all_combinations()):
        for clinical in ("none", "child"):
            doc = synthetic.make_case(tmp_path / f"c{i}{clinical}", combo, link=True, write=False, clinical=clinical)
            assert NETWORK.search(page.render(doc, actor=CLINICIAN)) is None


def test_the_intake_report_is_on_the_page_without_original_names(inbox, tmp_path):  # noqa: F811
    from dentalcase import build, intake
    case_dir = tmp_path / "case"
    report = intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True}, CLINICIAN)
    doc = build.build(__import__("json").loads((case_dir / "manifest.json").read_text()), case_dir)
    text = page.render(doc, report, actor=CLINICIAN)
    for fate in ("question", "quarantine", "duplicate", "module_result", "attachment"):
        assert page.term("fate_" + fate, "uk") in text
    for name in samples():
        assert name.rsplit("/", 1)[-1] not in text


def test_a_word_the_glossary_lacks_is_an_error():
    with pytest.raises(KeyError):
        page.term("made_up_word", "uk")


def test_an_attachment_says_its_quality_was_not_checked(tmp_path):
    from test_orchestrate import take_in

    from dentalcase import build, manifest

    case_dir = take_in(tmp_path, {"photo": b"%PDF-1.4\n%synthetic\n"}, declare_all=False)
    doc = build.build(manifest.compose(case_dir), case_dir)
    assert doc["studies"][0]["modality"] == "attachment"
    assert page.term("quality_not_checked", "uk") in page.render(doc, manifest.report(case_dir), "uk", actor=CLINICIAN)
