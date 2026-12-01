"""Phase 3, the confirmation queue (confirmations.py; decision Д-49; brief 5.8; PLT-REV-01; gate 3: «the confirmation
queue holds every confirmation the modules wait for»): from the modules' own outputs - the fixtures each module made
(phase 1a) and the fused phantom case run by the real dental-ct (phase 2) - every waiting status is an item, with the
module's own tool, and the platform's own items come from the case."""
from __future__ import annotations

import copy
import json
import shutil

import pytest

from dentalcase import case, confirmations, manifest, review, synthetic, vocab

from conftest import rebuild_outputs
from phantom_cases import CLINICIAN, CT, STUDY

OWN_REVIEW = ("scan_segmentation", "cbct_analysis", "ceph_analysis", "tmj_findings", "photo_analysis")
DONE = ("confirmed", "confirmed_with_changes")


def _by(items, what=None, result_id=None):
    return [i for i in items if (what is None or i["what"] == what) and (result_id is None
                                                                         or i["result_id"] == result_id)]


def held(doc: dict) -> list[str]:
    """What the queue misses of what the modules and the case say they wait for (empty when it holds all)."""
    items = confirmations.items(doc)
    missing = []
    for r in doc["module_results"]:
        if not r["accepted"]:
            continue
        mine = _by(items, result_id=r["result_id"])
        if r["kind"] in OWN_REVIEW and r["review"] not in DONE and not mine:
            missing.append(f"{r['result_id']}: review {r['source_review_status']}")
        side = (r["laterality"] or {}).get("side_confirmed")
        # a side the module does not confirm (none to confirm: a failed photo analysis has no photo)
        if r["kind"] in OWN_REVIEW and side is False and (r["laterality"] or {}).get("source_status") \
                and not [i for i in mine if i["what"] in (
                "ct_orientation_unconfirmed", "ceph_profile_side", "mri_joint_side", "photo_parity_undetermined")]:
            missing.append(f"{r['result_id']}: side")
        for b in r["module_blocks"] or []:
            if b.endswith(".view_source=model") or b.endswith(".view_source=assistant"):
                if not [i for i in mine if i["what"] == "photo_view_unconfirmed" and b in i["codes"]]:
                    missing.append(f"{r['result_id']}: {b}")
    for pointer, why in doc["null_reasons"].items():
        if pointer.startswith("/clinical_input/") and why["reason"] == "awaiting_clinician":
            code = "clinical_input." + ".".join(pointer.split("/")[2:]) + "=null"
            if not [i for i in items if i["what"] == "declaration_missing" and i["codes"] == [code]]:
                missing.append(pointer)
    return missing


def test_the_full_case_asks_what_each_module_waits_for_with_its_own_tool(full_case):
    items = confirmations.items(full_case)
    what = {(i["owner"], i["what"], i["detail"]) for i in items}
    assert ("dental-seg", "seg_labels_not_reviewed", None) in what
    assert ("dental-ct", "ct_report_not_signed", None) in what
    assert ("dental-ceph", "ceph_landmarks_not_confirmed", None) in what
    assert {("dental-tmj-mri", "mri_review_pending", None), ("dental-tmj-mri", "mri_joint_side", "L"),
            ("dental-tmj-mri", "mri_joint_side", "R")} <= what
    assert {("dental-photo", "photo_review_pending", None), ("dental-photo", "photo_parity_undetermined", None)} <= what
    tools = {i["what"]: i["tool"] for i in items}
    assert tools["mri_joint_side"] == {"kind": "command", "text": "tmjmri review-page; tmjmri review-apply"}
    assert tools["ct_report_not_signed"] == {"kind": "none", "text": "no_signing_tool"}
    assert tools["photo_review_pending"] == {"kind": "api", "text": "POST /v1/analyses/{analysis_id}/review"}
    # one MRI study is one review: its flags file asks nothing of its own
    flags = next(r for r in full_case["module_results"] if r["kind"] == "tmj_flags")
    assert not _by(items, result_id=flags["result_id"])
    assert held(full_case) == []
    assert confirmations.count(full_case) == len(items)


@pytest.mark.parametrize("modalities, variant", [
    *[((m,), {}) for m in vocab.MODALITIES],
    *[(("cbct",), {"ct": v}) for v in synthetic.VARIANTS["ct"]],
    *[(("ceph",), {"ceph": v}) for v in synthetic.VARIANTS["ceph"]],
    *[(("photo",), {"photo": v}) for v in synthetic.VARIANTS["photo"]],
    *[(("intraoral_scan", "cbct"), {"clinical": v}) for v in synthetic.VARIANTS["clinical"]],
    *[(("intraoral_scan",), {"jaws": v}) for v in synthetic.VARIANTS["jaws"]],
    (vocab.MODALITIES, {"damaged": True}),
])
def test_every_variant_of_the_synthetic_patient_has_every_wait_in_its_queue(tmp_path, modalities, variant):
    doc = synthetic.make_case(tmp_path, modalities, **variant)
    assert held(doc) == []


def test_an_orientation_a_view_and_a_profile_side_the_modules_wait_for_are_items(full_case):
    doc = copy.deepcopy(full_case)
    ct = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "cbct_analysis")
    ct["module_blocks"] = sorted(ct["module_blocks"] + ["qa.orientation.status=unconfirmed"])
    photo = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "photo_analysis")
    photo["module_blocks"] = sorted(photo["module_blocks"] + ["images.frontal_smile.view_source=assistant"])
    ceph = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "ceph_analysis")
    ceph["module_blocks"] = sorted(ceph["module_blocks"] + ["orientation.profile_side_check=not_checked"])
    items = confirmations.items(doc)
    assert _by(items, "ct_orientation_unconfirmed", ct["result_id"])[0]["tool"]["text"] == \
        "dentalct confirm-orientation"
    view = _by(items, "photo_view_unconfirmed", photo["result_id"])[0]
    assert (view["detail"], view["codes"]) == ("frontal_smile", ["images.frontal_smile.view_source=assistant"])
    assert _by(items, "ceph_profile_side", ceph["result_id"])[0]["codes"] == [
        "orientation.profile_side_check=not_checked"]


def test_a_result_its_module_marks_confirmed_asks_nothing(full_case):
    doc = copy.deepcopy(full_case)
    ceph = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "ceph_analysis")
    ceph.update(source_review_status="confirmed", review="confirmed")
    tmj = next(r for r in doc["module_results"] if r["accepted"] and r["kind"] == "tmj_findings")
    tmj.update(source_review_status="accepted", review="confirmed",
               module_blocks=[b for b in tmj["module_blocks"] if "laterality_confirmed" not in b])
    items = confirmations.items(doc)
    assert not _by(items, result_id=ceph["result_id"]) and not _by(items, result_id=tmj["result_id"])


# ------------------------------------------------------------------------------------------------ the platform's own
@pytest.fixture
def fused_copy(fused, tmp_path):
    shutil.copytree(fused[0], tmp_path / "case", symlinks=True)
    return tmp_path / "case", manifest.refresh(tmp_path / "case")


def test_the_fused_case_asks_for_its_pairs_causes_and_contradictions(fused_copy):
    _, doc = fused_copy
    items = confirmations.items(doc)
    pairs = {(i["what"], i["study_key"], i["detail"]) for i in items if i["what"].startswith("pair_")}
    # every pair whose merge waits for the clinician, and only where a decision lifts the wait
    assert ("pair_identity", STUDY["right"], f"lower:{CT}") in pairs
    assert {("pair_identity", STUDY["right"], f"upper:{CT}"), ("pair_side", STUDY["right"], f"upper:{CT}")} <= pairs
    assert ("pair_side", STUDY["right"], f"lower:{CT}") not in pairs              # its side is cross-checked
    # a pair the platform found inconsistent asks for its cause, never for a confirmation
    assert ("pair_cause", STUDY["other"], f"lower:{CT}") in pairs
    assert not {("pair_identity", STUDY["other"], f"lower:{CT}"), ("pair_side", STUDY["other"], f"upper:{CT}")} \
        & pairs
    assert len(_by(items, "contradiction")) == len(doc["contradictions"])
    for i in items:
        if i["decision"] and i["decision"]["kind"] != "result_use":
            assert review.basis(doc, i["decision"]["kind"], i["decision"]["subject"])    # a subject of the case
    ident = _by(items, "pair_identity")[0]
    assert ident["evidence"] and ident["tool"] == {"kind": "platform", "text": "review"}


def test_an_item_leaves_the_queue_once_the_clinician_has_decided(fused_copy):
    case_dir, doc = fused_copy
    pair = {"scan_study": STUDY["right"], "jaw": "lower", "cbct_study": CT}
    before = confirmations.count(doc)
    review.decide(case_dir, doc, CLINICIAN, "pair_identity", pair, "same_patient")
    doc = manifest.refresh(case_dir)
    assert not [i for i in confirmations.items(doc) if i["what"] == "pair_identity"
                and i["decision"]["subject"] == pair]
    assert confirmations.count(doc) == before - 1
    # the cause of the other visit named: its item goes; the visit's fusion not used: its contradictions go
    other = {"scan_study": STUDY["other"], "jaw": "lower", "cbct_study": CT}
    review.decide(case_dir, doc, CLINICIAN, "pair_identity", other, "another_patient", "another arch")
    doc = manifest.refresh(case_dir)
    assert not [i for i in confirmations.items(doc) if i["what"] == "pair_cause" and i["decision"]["subject"] == other]
    fusion = next(r for r in doc["module_results"] if r["result_id"] == review.pair_registrations(doc, other)[0][
        "result_id"])
    cited = [c["contradiction_id"] for c in doc["contradictions"] if fusion["result_id"] in c["sources"]]
    assert cited
    review.decide(case_dir, doc, CLINICIAN, "result_use", {"result_sha256": fusion["sha256"]}, "not_used",
                  "another patient's visit")
    doc = manifest.refresh(case_dir)
    assert not [i for i in confirmations.items(doc) if fusion["result_id"] in i["evidence"]]


def test_what_waits_for_the_user_per_installation_is_listed_apart(fused_copy):
    _, doc = fused_copy
    inst = confirmations.installation_items(doc)
    assert [i["what"] for i in inst] == ["ct_thresholds_not_approved"]
    assert not [i for i in confirmations.items(doc) if i["owner"] == "installation"]


def test_a_declaration_the_case_awaits_is_an_item_and_goes_once_declared(full_case):
    doc = copy.deepcopy(full_case)
    awaited = sorted(p for p, w in doc["null_reasons"].items()
                     if p.startswith("/clinical_input/") and w["reason"] == "awaiting_clinician")
    assert awaited
    assert len(_by(confirmations.items(doc), "declaration_missing")) == len(awaited)


def test_every_what_of_the_queue_has_a_glossary_term():
    import yaml
    from importlib import resources

    terms = {t["id"] for t in yaml.safe_load(resources.files("dentalcase").joinpath("glossary.yaml").read_text(
        encoding="utf-8"))["terms"]}
    whats = confirmations.WHAT + confirmations.INSTALLATION_WHAT
    assert [w for w in whats if f"queue_{w}" not in terms] == []
    reasons = {t for k, t in confirmations.MODULE_TOOLS.values() if k == "none"} | {"user_decision"}
    assert [r for r in reasons if f"tool_{r}" not in terms] == []
