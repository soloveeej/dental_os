"""Schemas are valid, agree with the rule domains, and the assembler always produces valid output."""

import copy

import pytest

from tmjmri import assemble as A
from tmjmri.examples import FIXED_NOW, build_examples, synthetic_ddwor_left, synthetic_ddwr_right, synthetic_study
from tmjmri.rules import load_rules
from tmjmri.schemas import SCHEMAS, load_schema, validation_errors


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def test_all_schemas_are_valid_2020_12():
    for name in SCHEMAS:
        assert load_schema(name)["$schema"].endswith("2020-12/schema")


@pytest.mark.parametrize("domain,def_name", [
    ("disc_closed_category", "disc_closed_category"),
    ("summary", "summary"),
    ("position_detail", "position_detail"),
    ("reduction", "reduction"),
    ("sagittal_component", "sagittal_component"),
    ("ml_component", "ml_component"),
    ("ddwor_subtype", "ddwor_subtype"),
    ("pb_criterion", "pb_criterion"),
    ("iz_criterion", "iz_criterion"),
    ("tri", "tri"),
])
def test_schema_enums_match_rule_domains(rules, domain, def_name):
    schema = load_schema("findings")
    assert list(schema["$defs"][def_name]["enum"]) == list(rules.domain(domain))


def test_block_enums_match_rule_domains(rules):
    d = load_schema("findings")["$defs"]
    assert d["effusion"]["properties"]["rdc_tmd"]["enum"] == list(rules.domain("effusion_rdc_tmd"))
    assert d["effusion"]["properties"]["larheim"]["enum"] == list(rules.domain("effusion_larheim"))
    assert d["effusion"]["properties"]["binary"]["enum"] == list(rules.domain("effusion_binary"))
    assert d["bone_marrow"]["properties"]["category"]["enum"] == list(rules.domain("marrow"))
    assert d["osseous"]["properties"]["djd_category"]["enum"] == list(rules.domain("djd_category"))
    assert d["osseous"]["properties"]["modality_basis"]["enum"] == list(rules.domain("modality_basis"))


def test_examples_are_valid_and_carry_disclaimers():
    docs = build_examples()
    f = docs["tmj_findings"]
    assert f["intended_use"].startswith("Research use only")
    assert f["disclaimer"]["uk"] == "Результат автоматичного аналізу. Висновок формує лікар."
    assert f["red_flags_assessed"] is False
    right, left = f["joints"]
    assert right["disc_closed"]["summary"] == "ddwr"
    assert right["disc_closed"]["position_detail"] == "anterior"
    assert right["disc_closed"]["pb_clock_by_method"]["slice_vertical"] == "10:24"
    assert left["disc_closed"]["summary"] == "ddwor"
    assert left["disc_closed"]["position_detail"] == "rotational_anteromedial"
    assert left["disc_open"]["ddwor_subtype"] == "with_limited_opening"
    assert left["effusion"]["rdc_tmd"] == "frank"
    assert left["osseous"]["djd_category"] == "indeterminate"
    assert left["osseous"]["modality_basis"] == "MRI_suspicion"
    # every joint needs review in v1: the side is never confirmed automatically
    for j in f["joints"]:
        assert j["needs_review"] and "laterality_not_confirmed" in j["review_reasons"]
        assert "red_flags_not_assessed" in j["limitations"]
        assert j["disc_closed"]["validation_status"] == "research"
        assert all(t["rule_id"] for t in j["disc_closed"]["rule_trace"])
    flags = docs["tmj_flags"]
    fr, fl = flags["joints"]
    assert fr["ddwor"]["value"] is False and fl["ddwor"]["value"] is True
    assert fl["effusion_frank"]["value"] is True
    assert fl["djd"]["value"] is None, "MRI absence of DJD must not become 'false'"
    assert fr["djd"]["basis"] == "not_assessed"


def test_pending_params_show_up_as_reasons():
    f = build_examples()["tmj_findings"]
    mob = f["joints"][0]["condyle_mobility"]
    assert mob["translation_category"] == "not_assessable"
    assert "param_pending:apex_tolerance_mm" in mob["reasons"]
    assert "param_pending:primary_reference_method" in f["joints"][0]["disc_closed"]["reasons"]


def _validate_joint(rules, joint_input):
    joint = A.assemble_joint(joint_input, rules)
    findings = A.build_findings(synthetic_study(), [joint], rules, now=FIXED_NOW)
    errs = validation_errors("findings", findings)
    assert not errs, errs
    flags = A.flags_from_findings(findings, now=FIXED_NOW)
    assert not validation_errors("flags", flags)
    return joint


def test_missing_open_mouth_never_gives_ddwor(rules):
    j = synthetic_ddwor_left()
    j.open_slices = []
    out = _validate_joint(rules, j)
    assert out["disc_open"]["reduction"] == "not_assessable"
    assert out["disc_closed"]["summary"] == "indeterminate"
    assert "reduction_not_assessable" in out["review_reasons"]


def test_method_conflict_gives_indeterminate(rules):
    j = synthetic_ddwr_right()
    for s in j.closed_slices:
        s.pb_angles = {"slice_vertical": 13.0, "condyle_eminence_perpendicular": 18.0}
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "indeterminate"
    assert out["disc_closed"]["pb_criterion"] == "method_conflict"
    assert "reference_method_sensitive" in out["disc_closed"]["reasons"]


def test_inadequate_opening_is_not_assessable_not_no(rules):
    j = synthetic_ddwor_left()
    j.reaches_posterior_slope = "no"
    out = _validate_joint(rules, j)
    assert out["disc_open"]["reduction"] == "not_assessable"
    assert out["disc_closed"]["summary"] != "ddwor"


def test_partial_lateral_displacement_and_no_coronal(rules):
    j = synthetic_ddwr_right()
    j.closed_slices[1].pb_angles = _a = {"slice_vertical": 3.0, "condyle_eminence_perpendicular": 4.0}
    j.closed_slices[1].iz = "between"
    j.closed_slices[2].pb_angles = dict(_a)
    j.closed_slices[2].iz = "between"
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "displaced"          # worst case across slices
    assert out["disc_closed"]["position_detail"] == "partial_anterior_lateral"
    assert out["direction"]["extent"] == "partial"
    j.coronal_available = False
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["position_detail"] == "not_assessable"
    assert out["direction"]["status"] == "not_assessable"


def test_normal_joint_without_open_series(rules):
    j = synthetic_ddwr_right()
    for s in j.closed_slices:
        s.pb_angles = {"slice_vertical": 2.0, "condyle_eminence_perpendicular": -3.0}
        s.iz = "between"
    j.open_slices = []
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["summary"] == "normal"
    assert out["disc_open"]["reduction"] == "not_applicable"


def test_no_closed_series_is_not_assessable(rules):
    j = synthetic_ddwr_right()
    j.closed_slices = []
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["summary"] == "not_assessable"
    assert out["disc_closed"]["status"] == "not_assessable"


def test_schema_rejects_unknown_fields_and_values(rules):
    findings = build_examples()["tmj_findings"]
    bad = copy.deepcopy(findings)
    bad["joints"][0]["disc_closed"]["category"] = "probably_fine"
    assert validation_errors("findings", bad)
    bad = copy.deepcopy(findings)
    bad["joints"][0]["disc_closed"]["surprise"] = 1
    assert validation_errors("findings", bad)
    bad = copy.deepcopy(findings)
    bad["intended_use"] = "Clinical use"
    assert validation_errors("findings", bad)


def test_duplicate_side_rejected(rules):
    j = A.assemble_joint(synthetic_ddwr_right(), rules)
    with pytest.raises(ValueError):
        A.build_findings(synthetic_study(), [j, j], rules)


# ------------------------------------------------- compliance audit of 2026-10-30
def test_pending_angle_uncertainty_and_disc_motion_are_visible(rules):
    f = build_examples()["tmj_findings"]
    left = f["joints"][1]
    assert "param_pending:angle_uncertainty_deg" in left["disc_closed"]["reasons"]
    assert "disc_motion_unknown" in left["disc_open"]["reasons"]
    j = synthetic_ddwor_left()
    j.disc_shift_mm = 0.4
    out = _validate_joint(rules, j)
    assert "param_pending:disc_motion_min_mm" in out["disc_open"]["reasons"]
    assert out["disc_open"]["reduction"] == "no"          # never "stuck" from a pending threshold


def test_stuck_disc_with_an_approved_motion_threshold(rules):
    from importlib import resources

    import yaml

    from tmjmri.rules import RuleSet

    raw = yaml.safe_load(resources.files("tmjmri.rules").joinpath("tmj_rules.yaml").read_text(encoding="utf-8"))
    raw["params"]["disc_motion_min_mm"].update(value=2.0, status="approved", source="test only")
    rs = RuleSet(raw)
    j = synthetic_ddwr_right()
    j.disc_shift_mm = 0.5
    out = A.assemble_joint(j, rs)
    assert out["disc_open"]["reduction"] == "stuck"
    assert out["disc_closed"]["summary"] == "indeterminate"


def test_ddwor_flag_points_to_the_open_mouth_slice():
    flags = build_examples()["tmj_flags"]
    left = flags["joints"][1]
    assert left["ddwor"]["value"] is True
    assert left["ddwor"]["evidence_ref"] == "se_33dd44ee55ff#5"


def test_report_from_inventory_and_side_conflict_blocks_it(rules, tmp_path):
    from synthetic_dicom import standard_bilateral_study, write_study
    from tmjmri.ingest.inventory import build_inventory

    spec, _ = standard_bilateral_study("philips")
    write_study(spec, tmp_path / "ok")
    inv, _ = build_inventory(tmp_path / "ok", salt="t")
    (st,) = inv["studies"]
    study = A.study_from_inventory(st, pseudo_id="SYNTH0002")
    joints = [A.assemble_joint(synthetic_ddwr_right(), rules), A.assemble_joint(synthetic_ddwor_left(), rules)]
    findings = A.build_findings(study, joints, rules, now=FIXED_NOW, inventory_study=st, record_git_sha=False)
    assert not validation_errors("findings", findings)
    assert study["scanner"]["vendor"] == "philips" and study["pediatric_mode"] == "no"
    assert "red_flags_not_assessed" in study["limitations"]
    assert any(s["used_for"] for s in study["series_found"])

    left = next(s for s in spec.series if s.description == "PD_TSE_SAG_L_CLOSED")
    left.description = "PD_TSE_SAG_R_CLOSED"           # side conflict
    write_study(spec, tmp_path / "conflict")
    inv2, _ = build_inventory(tmp_path / "conflict", salt="t")
    (st2,) = inv2["studies"]
    with pytest.raises(A.ReportBlocked):
        A.study_from_inventory(st2, pseudo_id="SYNTH0002")
    with pytest.raises(A.ReportBlocked):
        A.build_findings(study, joints, rules, inventory_study=st2, record_git_sha=False)


def test_git_sha_is_recorded_when_available(rules):
    sha = A.detect_git_sha()
    assert sha is None or len(sha) == 40
    f = A.build_findings(synthetic_study(), [], rules, now=FIXED_NOW)
    assert f["software"]["git_sha"] == sha


def test_clinical_input_loader_uses_clinical_opening_only():
    from tmjmri.examples import synthetic_clinical_input

    doc = synthetic_clinical_input()
    ctx = A.clinical_context_from_input(doc)
    assert ctx.interval_days == 12 and ctx.max_assisted_opening_mm == 33.0 and ctx.includes_vertical_overlap
    assert A.clinical_context_from_input({"schema_version": "0.1.1", "pseudo_id": "SYNTH0001"}) is None
