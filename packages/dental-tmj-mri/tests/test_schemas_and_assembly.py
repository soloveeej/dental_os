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
    assert f["out_of_scope_notice"]["uk"].startswith("Поза межами оцінки модуля")
    assert len(f["rules_sha256"]) == 64 and "angle_uncertainty_deg" in f["rules_provisional_params"]
    right, left = f["joints"]
    assert right["disc_closed"]["summary"] == "ddwr"
    assert right["disc_closed"]["position_detail"] == "anterior"
    assert right["disc_closed"]["reference_method"] == "condyle_centre_vertical"
    assert right["disc_closed"]["pb_clock_by_method"]["condyle_centre_vertical"] == "10:24"
    assert right["disc_closed"]["beyond_drace_10deg"] is True
    assert right["disc_open"]["opening_adequacy"] == "to_apex"
    # loose bodies come with stage (в) and the right marrow is not assessed in this example:
    # routing cannot say "no" and names what is missing
    assert right["radiologist_reading_recommended"] == "unknown"
    assert right["routing_reasons"] == ["not_assessed:edema_and_sclerosis", "not_assessed:loose_body"]
    assert left["disc_closed"]["summary"] == "ddwor"
    assert left["disc_closed"]["position_detail"] == "rotational_anteromedial"
    assert left["disc_open"]["ddwor_subtype"] == "with_limited_opening"
    assert left["disc_open"]["opening_adequacy"] == "less_than_apex"
    assert "non_reduction_may_reflect_submaximal_opening" in left["disc_open"]["reasons"]
    assert left["effusion"]["rdc_tmd"] == "frank" and left["effusion"]["grading_basis"] == "reference_sequence"
    assert left["radiologist_reading_recommended"] == "yes"
    assert left["osseous"]["djd_category"] == "indeterminate"
    assert left["osseous"]["modality_basis"] == "MRI_suspicion"
    assert left["wilkes_imaging_estimate"]["status"] == "not_in_v1"
    # every joint needs review in v1: the side is never confirmed automatically
    for j in f["joints"]:
        assert j["needs_review"] and "laterality_not_confirmed" in j["review_reasons"]
        assert "red_flags_not_assessed" in j["limitations"]
        assert j["disc_closed"]["validation_status"] == "research"
        assert all(t["rule_id"] for t in j["disc_closed"]["rule_trace"])
        assert j["instrument_check"]["result"] == "not_assessable"     # JMA rule disabled
    flags = docs["tmj_flags"]
    fr, fl = flags["joints"]
    assert fr["ddwor"]["value"] is False and fl["ddwor"]["value"] is True
    assert fl["effusion_frank"]["value"] is True
    assert fl["djd"]["value"] is None, "MRI absence of DJD must not become 'false'"
    assert fr["djd"]["basis"] == "not_assessed"
    assert flags["source"]["rules_sha256"] == f["rules_sha256"]


def _validate_joint(rules, joint_input):
    joint = A.assemble_joint(joint_input, rules)
    findings = A.build_findings(synthetic_study(), [joint], rules, now=FIXED_NOW)
    errs = validation_errors("findings", findings)
    assert not errs, errs
    flags = A.flags_from_findings(findings, now=FIXED_NOW)
    assert not validation_errors("flags", flags)
    return joint


def _angles(primary, secondary=None):
    return {"condyle_centre_vertical": primary, "eminence_slope_perpendicular": secondary,
            "frankfort_perpendicular": None}


def test_missing_open_mouth_never_gives_ddwor(rules):
    j = synthetic_ddwor_left()
    j.open_slices = []
    out = _validate_joint(rules, j)
    assert out["disc_open"]["reduction"] == "not_assessable"
    assert out["disc_closed"]["summary"] == "indeterminate"
    assert "reduction_not_assessable" in out["review_reasons"]


def test_borderline_angle_with_disagreeing_secondary_is_indeterminate(rules):
    # decision 2026-10-31, item 5: 13 deg is within 5 deg of the 15 deg limit; the secondary
    # method calls the disc anterior -> different sides of the threshold -> indeterminate
    j = synthetic_ddwr_right()
    for s in j.closed_slices:
        s.pb_angles = _angles(13.0, 4.0)
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "indeterminate"
    assert out["disc_closed"]["pb_criterion"] == "method_conflict"
    assert out["disc_closed"]["pb_borderline"] is True
    assert {"borderline", "borderline_methods_disagree", "reference_methods_disagree"} <= set(
        out["disc_closed"]["reasons"])


def test_borderline_angle_with_agreeing_secondary_keeps_the_primary(rules):
    j = synthetic_ddwr_right()
    for s in j.closed_slices:
        s.pb_angles = _angles(17.0, 3.0)                 # both anterior
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "displaced"
    assert out["disc_closed"]["pb_borderline"] is True and "borderline" in out["disc_closed"]["reasons"]
    assert out["disc_closed"]["needs_review"]


def test_secondary_disagreement_outside_the_band_is_only_a_flag(rules):
    j = synthetic_ddwr_right()
    for s in j.closed_slices:
        s.pb_angles = _angles(40.0, -2.0)                # primary clearly anterior, secondary not
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "displaced"
    assert "reference_methods_disagree" in out["disc_closed"]["reasons"]
    assert "borderline" not in out["disc_closed"]["reasons"]


def test_opening_below_minimum_translation_is_not_open(rules):
    j = synthetic_ddwor_left()
    j.translation_mm = 2.0                               # < translation_min_mm (3.0)
    out = _validate_joint(rules, j)
    assert out["disc_open"]["opening_adequacy"] == "not_open"
    assert out["disc_open"]["reduction"] == "not_assessable"
    assert out["disc_closed"]["summary"] != "ddwor"


def test_reduction_at_submaximal_opening_is_ddwr_without_caveat(rules):
    j = synthetic_ddwr_right()
    j.apex_offset_mm = -3.0                              # less_than_apex
    out = _validate_joint(rules, j)
    assert out["disc_open"]["opening_adequacy"] == "less_than_apex"
    assert out["disc_closed"]["summary"] == "ddwr"
    assert "non_reduction_may_reflect_submaximal_opening" not in out["disc_open"]["reasons"]


def test_apex_tolerance_grows_with_pixel_size(rules):
    j = synthetic_ddwr_right()
    j.apex_offset_mm = 1.5
    j.open_pixel_spacing_mm = 0.5                        # tol = max(1.0, 2 x 0.5) = 1.0
    assert A.assemble_joint(j, rules)["condyle_mobility"]["mobility"] == "beyond_apex"
    j.open_pixel_spacing_mm = 0.8                        # tol = 1.6
    assert A.assemble_joint(j, rules)["condyle_mobility"]["mobility"] == "to_apex"


def test_partial_lateral_displacement_and_no_coronal(rules):
    j = synthetic_ddwr_right()
    for s in j.closed_slices[1:]:
        s.pb_angles = _angles(3.0, -8.0)
        s.iz = "between"
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "displaced"          # worst case across slices
    assert out["disc_closed"]["position_detail"] == "partial_anterior_lateral"
    assert out["direction"]["extent"] == "partial"
    j.coronal_available = False
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["position_detail"] == "not_assessable"
    assert out["direction"]["status"] == "not_assessable"


def test_lateral_slice_normal_variant_flag(rules):
    # Rammelsberg et al. 1997 / decision item 1: only the most lateral slice displaced, <= 30 deg
    j = synthetic_ddwr_right()
    j.closed_slices[0].pb_angles = _angles(25.0, 12.0)
    for s in j.closed_slices[1:]:
        s.pb_angles = _angles(3.0, -8.0)
        s.iz = "between"
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "displaced"           # worst case unchanged
    assert "lateral_slice_normal_variant_possible" in out["disc_closed"]["reasons"]
    j.closed_slices[0].pb_angles = _angles(35.0, 20.0)
    out = _validate_joint(rules, j)
    assert "lateral_slice_normal_variant_possible" not in out["disc_closed"]["reasons"]


def test_normal_needs_all_three_thirds(rules):
    j = synthetic_ddwr_right()
    for s in j.closed_slices:
        s.pb_angles = _angles(2.0, -9.0)
        s.iz = "between"
    j.open_slices = []
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["summary"] == "normal"
    assert out["disc_open"]["reduction"] == "not_applicable"
    j.closed_slices[2].visibility = "not_visible"                  # medial third not identified
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "indeterminate"
    assert "incomplete_coverage" in out["disc_closed"]["reasons"]
    for s in j.closed_slices:
        s.visibility = "not_visible"
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "not_visible"


def test_no_closed_series_is_not_assessable(rules):
    j = synthetic_ddwr_right()
    j.closed_slices = []
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["summary"] == "not_assessable"
    assert out["disc_closed"]["status"] == "not_assessable"


def test_effusion_on_non_reference_sequence(rules):
    j = synthetic_ddwr_right()
    j.effusion_sequence, j.rdc_grade, j.fluid_beyond_contours = "non_reference", "frank", "yes"
    out = _validate_joint(rules, j)
    eff = out["effusion"]
    assert (eff["rdc_tmd"], eff["larheim"], eff["binary"], eff["grading_basis"]) == (
        "frank", "not_assessable", "present", "non_reference_sequence")
    j.effusion_sequence = "none"
    eff = _validate_joint(rules, j)["effusion"]
    assert (eff["rdc_tmd"], eff["binary"], eff["status"]) == ("not_assessable", "not_assessable", "not_assessable")


def test_effusion_binary_from_table_2_even_without_a_grade(rules):
    # Decision 2026-11-03, item 0: the table-2 criterion is operational; a missing grade does
    # not hide it, and a disagreement with the grade goes to review.
    j = synthetic_ddwr_right()                                  # moderate -> slight; table 2 "no"
    eff = _validate_joint(rules, j)["effusion"]
    assert (eff["rdc_tmd"], eff["binary"], eff["needs_review"]) == ("slight", "absent", False)
    j.fluid_beyond_contours = "yes"
    out = _validate_joint(rules, j)
    assert (out["effusion"]["binary"], out["effusion"]["needs_review"]) == ("present", True)
    assert "effusion_criteria_disagree" in out["effusion"]["reasons"]
    j.larheim_grade = "unknown"                                 # no grade, table 2 known
    eff = _validate_joint(rules, j)["effusion"]
    assert (eff["rdc_tmd"], eff["binary"], eff["status"]) == ("not_assessable", "present", "assessed")


def test_pb_tangent_control_routes_the_joint_to_review(rules):
    j = synthetic_ddwr_right()
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["needs_review"] is False
    assert out["disc_closed"]["pb_line_landmark"] == "junction"
    assert [s["pb_tangent_offset_deg"] for s in out["disc_closed"]["per_slice"]] == [2.0, 2.0, 2.0]
    j.closed_slices[0].pb_tangent_offset_deg = 12.0             # thickened posterior band on one slice
    out = _validate_joint(rules, j)
    assert out["disc_closed"]["category"] == "displaced"        # the category is not changed
    assert out["disc_closed"]["needs_review"] is True
    assert {"pb_tangent_line_disagrees", "borderline"} <= set(out["disc_closed"]["reasons"])
    assert out["disc_closed"]["per_slice"][0]["pb_borderline"] is True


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
def test_disc_motion_and_stuck_disc(rules):
    # decision 2026-10-31, item 6: an anteriorly displaced disc that barely moves and stays
    # anterior is DDwoR, not a stuck disc
    left = build_examples()["tmj_findings"]["joints"][1]
    assert left["disc_open"]["reduction"] == "no" and left["disc_closed"]["summary"] == "ddwor"
    j = synthetic_ddwr_right()
    j.disc_shift_mm = None
    out = _validate_joint(rules, j)
    assert "disc_motion_unknown" in out["disc_open"]["reasons"]


def test_stuck_disc_needs_no_motion_and_iz_behind_the_condyle(rules):
    j = synthetic_ddwr_right()
    j.disc_shift_mm = 0.5                                # < disc_motion_min_mm (2.0)
    for s in j.open_slices:
        s.iz_open = "posterior"                          # condyle passed under a disc that stayed
    out = _validate_joint(rules, j)
    assert out["disc_open"]["reduction"] == "stuck"
    assert out["disc_closed"]["summary"] == "indeterminate"
    assert "stuck_disc_suspected" in out["disc_open"]["reasons"]
    j.translation_mm = 2.0                               # condyle did not translate enough
    assert _validate_joint(rules, j)["disc_open"]["reduction"] == "not_assessable"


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
    assert A.clinical_context_from_input({"schema_version": "0.2.0", "pseudo_id": "SYNTH0001"}) is None
    doc["jaw_motion_analysis"] = {"device": "zebris_jma", "interval_days_to_mri": 8,
                                  "condylar_path": {"L": {"length_mm": 15.2, "max_opening_chord_mm": 12.4}}}
    ctx = A.clinical_context_from_input(doc, side="L")
    assert ctx.jma_max_opening_chord_mm == 12.4 and ctx.jma_interval_days == 8
