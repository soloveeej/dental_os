"""Rule engine: loading checks, truth tables, aggregation, pending [PARAM] behaviour."""

import copy
import itertools

import pytest
import yaml

from tmjmri.rules import ParamPending, RuleSet, RulesError, load_rules
from tmjmri.rules import aggregate, criteria


@pytest.fixture(scope="module")
def rules():
    return load_rules()


@pytest.fixture()
def raw():
    from importlib import resources

    text = resources.files("tmjmri.rules").joinpath("tmj_rules.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


# ---------------------------------------------------------------- loading / validation
def test_packaged_rules_load_and_cover_every_combination(rules):
    assert rules.version == "0.6.0"
    rules.check()  # raises if any rule is unreachable
    for table in rules.tables.values():
        assert not table.rules[-1].when, f"{table.name}: last rule must be the default"


def test_decided_params_are_approved_and_the_table_values_provisional(rules):
    # decisions of 2026-10-31: no [PARAM] is pending; the values of the item-5 table are
    # approved but preliminary (assumption 13); mobility has no mm thresholds any more
    assert rules.pending_params() == []
    assert {"angle_uncertainty_deg", "apex_tolerance_mm", "translation_min_mm", "disc_motion_min_mm",
            "jma_tolerance_mm"} <= set(rules.provisional_params())
    assert "mobility_thresholds" not in rules.params
    assert rules.param("primary_reference_method") == "condyle_centre_vertical"
    assert rules.param("secondary_reference_method") == "eminence_slope_perpendicular"
    assert (rules.param("angle_uncertainty_deg"), rules.param("translation_min_mm"),
            rules.param("disc_motion_min_mm"), rules.param("apex_tolerance_mm")) == (5.0, 3.0, 2.0, 1.0)
    assert not rules.feature_enabled("jma_comparison")
    assert len(rules.sha256) == 64


def test_a_pending_param_is_null_and_raises(raw):
    pending = copy.deepcopy(raw)
    pending["params"]["apex_tolerance_mm"].update(value=None, status="pending")
    pending["params"]["apex_tolerance_mm"].pop("provisional")
    rs = RuleSet(pending)
    with pytest.raises(ParamPending) as exc:
        rs.param("apex_tolerance_mm")
    assert exc.value.reason == "param_pending:apex_tolerance_mm"
    assert criteria.translation_category(3.0, rs, 0.5) == ("not_assessable", ["param_pending:apex_tolerance_mm"])


def test_approved_params_have_sources(rules):
    for name, spec in rules.params.items():
        if spec["status"] == "approved":
            assert spec["value"] is not None
            assert spec.get("source") or spec.get("note"), name


def test_unquoted_yes_no_is_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["domains"]["tri"] = [True, False, "unknown"]  # what YAML makes of unquoted yes/no
    with pytest.raises(RulesError, match="not a string"):
        RuleSet(bad)


def test_shadowed_rule_is_rejected(raw):
    bad = copy.deepcopy(raw)
    rules_list = bad["tables"]["summary"]["rules"]
    # Put a broad rule first: SUM-04 (displaced + reduction yes) can then never fire.
    rules_list.insert(0, {"id": "SUM-00", "when": {"closed": "displaced"},
                          "then": {"summary": "indeterminate"}, "source": "test"})
    with pytest.raises(RulesError, match="unreachable"):
        RuleSet(bad)


def test_pending_param_with_value_is_rejected(raw):
    bad = copy.deepcopy(raw)
    bad["params"]["translation_min_mm"].update(status="pending", provisional=False)  # a number without approval
    with pytest.raises(RulesError, match="pending"):
        RuleSet(bad)


def test_config_hash_follows_the_text(raw):
    a, b = RuleSet(raw), RuleSet(copy.deepcopy(raw))
    assert a.sha256 == b.sha256
    changed = copy.deepcopy(raw)
    changed["params"]["translation_min_mm"]["value"] = 3.5
    assert RuleSet(changed).sha256 != a.sha256


def test_rule_without_source_is_rejected(raw):
    bad = copy.deepcopy(raw)
    del bad["tables"]["summary"]["rules"][0]["source"]
    with pytest.raises(RulesError, match="source"):
        RuleSet(bad)


def test_default_must_be_last(raw):
    bad = copy.deepcopy(raw)
    rules_list = bad["tables"]["marrow"]["rules"]
    rules_list.append({"id": "MA-98", "when": {"edema": "no"}, "then": rules_list[0]["then"], "source": "x"})
    with pytest.raises(RulesError, match="last rule"):
        RuleSet(bad)


def test_decide_validates_inputs(rules):
    with pytest.raises(ValueError):
        rules.decide("disc_closed_slice", visibility="visible", pb="normal")
    with pytest.raises(ValueError):
        rules.decide("disc_closed_slice", visibility="visible", pb="sideways", iz="between")


# Prompt section 14: "every category has an 'indeterminate / not assessable' state".
UNKNOWN_STATES = {"indeterminate", "not_assessable", "unknown", "not_visible"}
# Domains that say where a value came from, not what was found.
PROVENANCE_DOMAINS = {"modality_basis", "grading_basis"}


def test_every_output_category_has_a_reachable_unknown_state(rules):
    for table in rules.tables.values():
        for out, domain in table.outputs.items():
            if domain in PROVENANCE_DOMAINS:
                continue
            assert UNKNOWN_STATES & set(rules.domain(domain)), f"{table.name}.{out} ({domain})"
            produced = {rule.then[out] for rule in table.rules}
            assert UNKNOWN_STATES & produced, f"{table.name}.{out}: no rule yields an unknown state"


# ---------------------------------------------------------------- section 4.2 truth table
def test_disc_closed_slice_truth_table(rules):
    expected = {
        ("normal", "between"): "normal",
        ("anterior", "anterior"): "displaced",
    }
    for pb, iz in itertools.product(rules.domain("pb_criterion"), rules.domain("iz_criterion")):
        d = rules.decide("disc_closed_slice", visibility="visible", pb=pb, iz=iz)
        if (pb, iz) in expected:
            assert d["category"] == expected[(pb, iz)], (pb, iz)
            assert not d.needs_review
        else:
            # every mixed combination (one criterion of two) is indeterminate + review
            assert d["category"] == "indeterminate", (pb, iz)
            assert d.needs_review, (pb, iz)
    d = rules.decide("disc_closed_slice", visibility="not_visible", pb="normal", iz="between")
    assert d["category"] == "not_visible" and d.rule_id == "DCS-01"


def test_method_conflict_is_indeterminate(rules):
    # our rule of use of the secondary method, provisional (decision 2026-11-03, item 1)
    for iz in rules.domain("iz_criterion"):
        d = rules.decide("disc_closed_slice", visibility="visible", pb="method_conflict", iz=iz)
        assert (d["category"], d.rule_id, d.rule_status) == ("indeterminate", "DCS-05", "provisional")
        assert d.needs_review and "reference_methods_conflict" in d.flags


# ---------------------------------------------------------------- section 4.3
def test_reduction_never_substitutes_no_when_not_assessable(rules):
    for opening in ("not_open", "not_assessable"):
        for iz, moves in itertools.product(rules.domain("iz_criterion"), rules.domain("tri")):
            d = rules.decide("reduction_slice", closed="displaced", opening=opening, iz_open=iz, disc_moves=moves)
            assert d["reduction"] == "not_assessable"


def test_reduction_yes_no(rules):
    def red(closed, opening, iz, moves="yes"):
        return rules.decide("reduction_slice", closed=closed, opening=opening, iz_open=iz, disc_moves=moves)

    assert red("displaced", "to_apex", "between")["reduction"] == "yes"
    assert red("displaced", "less_than_apex", "between")["reduction"] == "yes"      # valid at submaximal opening
    assert red("displaced", "beyond_apex", "anterior")["reduction"] == "no"
    d = red("displaced", "less_than_apex", "anterior")
    assert d["reduction"] == "no" and "non_reduction_may_reflect_submaximal_opening" in d.flags and d.needs_review
    assert red("normal", "to_apex", "between")["reduction"] == "not_applicable"
    # decision 2026-10-31, item 6: stuck needs no disc motion AND the IZ behind the condyle
    assert red("normal", "to_apex", "posterior", "no")["reduction"] == "stuck"
    assert red("normal", "to_apex", "between", "no")["reduction"] == "not_applicable"
    assert red("displaced", "to_apex", "anterior", "no")["reduction"] == "no"       # ordinary DDwoR


def test_opening_adequacy_is_the_section_4_6_category(rules):
    assert criteria.opened(2.9, rules) == "no" and criteria.opened(3.0, rules) == "yes"
    assert criteria.opened(None, rules) == "unknown"
    for cat in ("less_than_apex", "to_apex", "beyond_apex"):
        assert rules.decide("opening_adequacy", opened="yes", category=cat)["opening"] == cat
    assert rules.decide("opening_adequacy", opened="no", category="beyond_apex")["opening"] == "not_open"
    assert rules.decide("opening_adequacy", opened="unknown", category="to_apex")["opening"] == "not_assessable"
    assert rules.decide("opening_adequacy", opened="yes", category="not_assessable")["opening"] == "not_assessable"


# ---------------------------------------------------------------- summary
@pytest.mark.parametrize(
    "closed,sagittal,ml,reduction,expected",
    [
        ("displaced", "anterior", "none", "yes", "ddwr"),
        ("displaced", "anterior", "lateral", "no", "ddwor"),         # rotational ADD is still ADD
        ("displaced", "anterior", "none", "not_assessable", "indeterminate"),
        ("normal", "none", "none", "not_applicable", "normal"),
        ("normal", "none", "not_assessable", "not_applicable", "normal"),
        ("normal", "none", "lateral", "not_applicable", "displaced_other"),
        ("indeterminate", "posterior", "none", "not_assessable", "displaced_other"),
        ("not_visible", "indeterminate", "none", "not_assessable", "not_visible"),
        ("not_assessable", "not_assessable", "not_assessable", "not_assessable", "not_assessable"),
        ("normal", "none", "none", "stuck", "indeterminate"),
        ("indeterminate", "indeterminate", "none", "not_assessable", "indeterminate"),
    ],
)
def test_summary(rules, closed, sagittal, ml, reduction, expected):
    d = rules.decide("summary", closed=closed, sagittal=sagittal, ml=ml, reduction=reduction)
    assert d["summary"] == expected
    if expected in ("displaced_other", "indeterminate", "not_visible"):
        assert d.needs_review


def test_summary_never_ddwor_without_assessed_reduction(rules):
    for combo in itertools.product(*(rules.domain(rules.tables["summary"].inputs[n])
                                     for n in rules.tables["summary"].inputs)):
        inputs = dict(zip(rules.tables["summary"].inputs, combo))
        d = rules.decide("summary", **inputs)
        if d["summary"] == "ddwor":
            assert inputs["reduction"] == "no"
        if d["summary"] == "ddwr":
            assert inputs["reduction"] == "yes"


# ---------------------------------------------------------------- Tasaki position
def test_position_detail(rules):
    def pd(pattern, ml, sag="anterior"):
        return rules.decide("position_detail", pattern=pattern, ml=ml, sagittal=sag)["detail"]

    assert pd("all_displaced", "none") == "anterior"
    assert pd("lateral_part", "none") == "partial_anterior_lateral"
    assert pd("medial_part", "none") == "partial_anterior_medial"
    assert pd("all_displaced", "lateral") == "rotational_anterolateral"
    assert pd("medial_part", "medial") == "rotational_anteromedial"
    assert pd("all_normal", "lateral", "none") == "lateral"
    assert pd("all_normal", "none", "none") == "superior"
    assert pd("all_displaced", "not_assessable") == "not_assessable"
    assert pd("incomplete", "none") == "indeterminate"
    assert pd("all_normal", "none", "posterior") == "posterior"
    # clinical-definitions 4.2/4.4: without a coronal series the detailed position is not assessable,
    # also for a posterior disc (rules 0.1.1)
    assert pd("all_normal", "not_assessable", "posterior") == "not_assessable"


# ---------------------------------------------------------------- effusion / marrow / bone
def test_effusion_mapping_and_sequence_gate(rules):
    m = {"none_or_minimal": "absent", "moderate": "slight", "marked": "frank", "extensive": "frank"}
    for lar, rdc in m.items():
        d = rules.decide("effusion_grade", sequence="reference", larheim=lar, rdc_direct="unknown")
        assert (d["rdc_tmd"], d["larheim"], d["basis"]) == (rdc, lar, "reference_sequence")
    # STIR / PD FS: RDC levels only (decision 2026-10-31, item 3)
    for rdc in ("absent", "slight", "frank"):                  # no Larheim grade off the reference sequence
        d = rules.decide("effusion_grade", sequence="non_reference", larheim="marked", rdc_direct=rdc)
        assert (d["rdc_tmd"], d["larheim"], d["basis"]) == (rdc, "not_assessable", "non_reference_sequence")
    d = rules.decide("effusion_grade", sequence="none", larheim="marked", rdc_direct="frank")
    assert d["rdc_tmd"] == "not_assessable" and "no_fluid_sensitive_closed_series" in d.flags


def test_effusion_binary_follows_table_2_with_fallbacks(rules):
    # Decision 2026-11-03, item 0: the binary definition of Ahmad & Schiffman 2016, table 2 is
    # the operational criterion; Westesson & Brooks 1992 only as the fallback; without an image
    # criterion the RDC/TMD definition (frank); disagreements with the grade go to review.
    def eb(rdc, beyond="unknown", line="unknown", sequence="reference"):
        return rules.decide("effusion_binary", sequence=sequence, rdc=rdc, beyond_contours=beyond,
                            more_than_line=line)

    d = eb("frank", beyond="yes", line="no")                   # table 2 decides, the fallback is ignored
    assert (d["binary"], d.rule_id, d.needs_review) == ("present", "EB-03", False)
    d = eb("slight", beyond="yes")
    assert d["binary"] == "present" and d.needs_review and "effusion_criteria_disagree" in d.flags
    d = eb("not_assessable", beyond="yes")                     # table 2 alone is enough
    assert (d["binary"], d.needs_review) == ("present", False)
    d = eb("frank", beyond="no", line="yes")
    assert d["binary"] == "absent" and d.needs_review and "effusion_criteria_disagree" in d.flags
    assert eb("absent", beyond="no")["binary"] == "absent"
    d = eb("slight", line="yes")                               # fallback only when table 2 is unknown
    assert d["binary"] == "present" and {"effusion_fallback_criterion", "effusion_criteria_disagree"} <= set(d.flags)
    d = eb("absent", line="no")
    assert (d["binary"], d.needs_review) == ("absent", False) and "effusion_fallback_criterion" in d.flags
    d = eb("frank")                                            # no image criterion at all
    assert d["binary"] == "present" and "effusion_image_criterion_not_available" in d.flags
    assert eb("slight")["binary"] == "absent"
    assert eb("not_assessable")["binary"] == "not_assessable"
    for beyond, line in itertools.product(rules.domain("tri"), repeat=2):  # no fluid-sensitive series
        d = eb("not_assessable", beyond=beyond, line=line, sequence="none")
        assert d["binary"] == "not_assessable" and "no_fluid_sensitive_closed_series" in d.flags


def test_radiologist_routing(rules):
    def rr(loose, big, combo):
        return rules.decide("radiologist_routing", loose_body=loose, large_effusion_with_marrow_change=big,
                            edema_and_sclerosis=combo)["recommended"]

    assert rr("yes", "unknown", "unknown") == "yes"
    assert rr("no", "yes", "no") == "yes"
    assert rr("no", "no", "yes") == "yes"
    assert rr("no", "no", "no") == "no"
    assert rr("no", "unknown", "no") == "unknown"


def test_marrow(rules):
    d = rules.decide("marrow", sequence_ok="yes", edema="yes", sclerosis="yes")
    assert d["category"] == "edema_and_sclerosis" and d["osteonecrosis_suspected"] == "yes" and d.needs_review
    assert rules.decide("marrow", sequence_ok="no", edema="yes", sclerosis="yes")["category"] == "not_assessable"
    assert rules.decide("marrow", sequence_ok="yes", edema="yes", sclerosis="unknown")["osteonecrosis_suspected"] == "unknown"


def test_djd_on_mri_is_always_screening(rules):
    for djd, ind in itertools.product(("yes", "no"), ("yes", "no")):
        d = rules.decide("djd", djd_feature=djd, indeterminate_feature=ind, modality="MRI")
        assert d["basis"] == "MRI_suspicion" and d["cbct_recommended"] == "yes"
    assert rules.decide("djd", djd_feature="yes", indeterminate_feature="no", modality="CBCT")["basis"] == "CBCT"
    assert rules.decide("djd", djd_feature="no", indeterminate_feature="yes", modality="MRI")["category"] == "indeterminate"


def test_djd_inputs_and_grade(rules):
    assert criteria.djd_inputs(["flattening"]) == ("no", "yes")
    assert criteria.djd_inputs(["subcortical_sclerosis_local", "osteophyte"]) == ("yes", "yes")
    small = {"type": "osteophyte", "size_mm": 1.2, "visible_in_two_orientations": True}
    big = {"type": "surface_erosion", "size_mm": 2.0, "visible_in_two_orientations": True}
    assert criteria.djd_grade([small], rules) == (1, [])
    assert criteria.djd_grade([big], rules) == (2, [])
    assert criteria.djd_grade([small, dict(small)], rules)[0] == 2
    two_cysts = [{"type": "subcortical_pseudocyst", "size_mm": 1.0, "visible_in_two_orientations": True}] * 2
    assert criteria.djd_grade(two_cysts, rules)[0] == 2
    one_view = {"type": "osteophyte", "size_mm": 3.0, "visible_in_two_orientations": False}
    assert criteria.djd_grade([one_view], rules) == (None, ["most_severe_not_in_two_orientations"])
    assert criteria.djd_grade([{"type": "generalized_sclerosis"}], rules) == (None, ["no_gradable_feature"])


# ---------------------------------------------------------------- criteria from measurements
def test_pb_criterion_boundaries(rules):
    assert criteria.pb_criterion(15.0, rules) == "normal"      # 11:30 inclusive
    assert criteria.pb_criterion(15.01, rules) == "anterior"   # "anterior to 11:30" is strict
    assert criteria.pb_criterion(-15.0, rules) == "normal"     # 12:30 inclusive
    assert criteria.pb_criterion(-15.01, rules) == "posterior"
    assert criteria.pb_criterion(None, rules) == "not_identified"


def test_pb_assess_primary_decides_secondary_checks_borderline(rules):
    def pb(p, sec=None):
        return criteria.pb_assess({"condyle_centre_vertical": p, "eminence_slope_perpendicular": sec}, rules)

    r = pb(30.0, 12.0)
    assert (r.criterion, r.borderline, r.method_used) == ("anterior", False, "condyle_centre_vertical")
    assert r.beyond_drace_10deg is True and r.reasons == ()
    r = pb(14.0, 3.0)                                    # band 10-20 deg, secondary anterior
    assert r.criterion == "method_conflict" and {"borderline", "borderline_methods_disagree"} <= set(r.reasons)
    r = pb(14.0, -3.0)                                   # band, both not anterior
    assert r.criterion == "normal" and r.borderline and "reference_methods_disagree" not in r.reasons
    r = pb(14.0)                                         # band, secondary not computable
    assert r.criterion == "normal" and "secondary_method_not_computable" in r.reasons
    r = pb(40.0, -1.0)                                   # outside the band: flag only
    assert r.criterion == "anterior" and "reference_methods_disagree" in r.reasons
    r = pb(-12.0)                                        # band around 12:30
    assert r.criterion == "normal" and r.borderline
    r = pb(8.0, -5.0)                                    # within 5 deg of the Drace 10 deg limit
    assert r.beyond_drace_10deg is False and "drace_borderline" in r.reasons
    r = pb(None, 20.0)                                   # the secondary never decides alone
    assert r.criterion == "not_identified" and "primary_method_not_computable" in r.reasons


def test_pb_tangent_control_marks_borderline_without_changing_the_category(rules):
    # Decision 2026-11-03, item 2: main angle = line from the centre to the junction; the
    # tangent angle is a control; a difference above angle_uncertainty_deg -> borderline +
    # needs_review (assemble routes "borderline" to review); the category stays.
    band = rules.param("angle_uncertainty_deg")
    angles = {"condyle_centre_vertical": 40.0, "eminence_slope_perpendicular": 25.0}
    r = criteria.pb_assess(angles, rules, tangent_offset_deg=band)          # at the tolerance: no flag
    assert (r.criterion, r.borderline, r.reasons) == ("anterior", False, ())
    for offset in (band + 0.01, -(band + 0.01)):
        r = criteria.pb_assess(angles, rules, tangent_offset_deg=offset)
        assert (r.criterion, r.borderline) == ("anterior", True)
        assert {"pb_tangent_line_disagrees", "borderline"} <= set(r.reasons)
    r = criteria.pb_assess({"condyle_centre_vertical": 13.0, "eminence_slope_perpendicular": -2.0}, rules,
                           tangent_offset_deg=9.0)                         # already borderline: one reason
    assert r.reasons.count("borderline") == 1 and "pb_tangent_line_disagrees" in r.reasons
    assert criteria.pb_assess(angles, rules, tangent_offset_deg=None).reasons == ()


def test_translation_category_with_pixel_dependent_tolerance(rules):
    tc = criteria.translation_category
    assert tc(-1.5, rules, 0.4)[0] == "less_than_apex"
    assert tc(0.5, rules, 0.4)[0] == "to_apex"
    assert tc(1.01, rules, 0.4)[0] == "beyond_apex"             # tol = max(1.0, 0.8) = 1.0
    assert tc(1.01, rules, 0.6)[0] == "to_apex"                 # tol = max(1.0, 1.2) = 1.2
    # a missing PixelSpacing is unknown, never 1.0: no millimetre, no category (decision 2026-11-06, item 1)
    assert tc(1.5, rules) == ("not_assessable", ["pixel_spacing_unknown"])
    assert tc(None, rules)[0] == "not_assessable"


def test_apex_band_is_symmetric_and_inclusive(rules):
    # Decision 2026-11-01, item 3(б): |Delta| <= tol -> to_apex, Delta > tol -> beyond_apex,
    # Delta < -tol -> less_than_apex (the row the received table had cut off).
    tc = criteria.translation_category
    for pixel, tol in ((0.4, 1.0), (0.75, 1.5)):                 # tol = max(1.0, 2 x pixel)
        assert tc(tol, rules, pixel)[0] == tc(-tol, rules, pixel)[0] == "to_apex"
        assert tc(tol + 1e-6, rules, pixel)[0] == "beyond_apex"
        assert tc(-tol - 1e-6, rules, pixel)[0] == "less_than_apex"


def test_jma_comparison(raw, rules):
    assert criteria.jma_comparison(10.0, 12.0, 5, rules) == ("not_assessable", ["jma_comparison_not_enabled"])
    on = copy.deepcopy(raw)
    on["features"]["jma_comparison"]["enabled"] = True
    rs = RuleSet(on)
    assert criteria.jma_comparison(16.0, 12.0, 5, rs)[0] == "instrument_discrepancy"   # > 12 + 3
    assert criteria.jma_comparison(8.0, 12.0, 5, rs)[0] == "submaximal"                # < 12 - 3
    assert criteria.jma_comparison(11.0, 12.0, 5, rs)[0] == "consistent"
    assert criteria.jma_comparison(11.0, 12.0, 45, rs)[0] == "not_assessable"          # > 30 days


def test_pullinger(rules):
    idx, cat = criteria.pullinger(3.0, 2.0, rules)     # P > A: condyle anterior
    assert round(idx, 1) == 20.0 and cat == "anterior"
    assert criteria.pullinger(2.0, 2.0, rules)[1] == "concentric"
    assert criteria.pullinger(1.5, 2.0, rules)[1] == "posterior"   # -14.3 %
    assert criteria.pullinger(2.2, 2.0, rules)[1] == "concentric"  # +4.8 %
    assert criteria.pullinger(0.0, 0.0, rules) == (None, "not_assessable")


def test_clinical_data_freshness_and_opening(rules):
    assert criteria.clinical_freshness(None, rules) == "absent"
    assert criteria.clinical_freshness(30, rules) == "fresh"
    assert criteria.clinical_freshness(-31, rules) == "stale"
    assert criteria.opening_below_limit(38.0, True, None, rules) == "yes"
    assert criteria.opening_below_limit(37.0, False, 3.0, rules) == "no"   # 40 mm incl. overlap
    assert criteria.opening_below_limit(37.0, None, None, rules) == "unknown"
    d = rules.decide("ddwor_subtype", summary="ddwor", clinical="stale", opening_below_limit="yes")
    assert d["subtype"] == "unknown"


# ---------------------------------------------------------------- aggregation
def test_disc_closed_aggregation_worst_case_and_coverage(rules):
    def agg(**kw):
        return aggregate.disc_closed_joint([(k.rstrip("0123456789"), v) for k, v in kw.items()], rules)

    assert agg(lateral="displaced", central="normal", medial="normal")[0] == "displaced"
    assert agg(lateral="displaced", central="not_visible")[0] == "displaced"     # where identified
    assert agg(lateral="normal", central="normal", medial="normal") == ("normal", [])
    # decision 2026-10-31, item 6: normal needs every third identified and normal
    assert agg(lateral="not_visible", central="normal", medial="normal") == ("indeterminate", ["incomplete_coverage"])
    assert agg(central="normal", medial="normal") == ("indeterminate", ["incomplete_coverage"])
    assert agg(lateral="normal", lateral2="not_visible", central="normal", medial="normal")[0] == "normal"
    assert agg(lateral="not_visible", central="not_visible")[0] == "not_visible"
    assert agg(central="indeterminate", medial="normal")[0] == "indeterminate"
    assert agg()[0] == "not_assessable"


def test_lateral_variant_flag(rules):
    lv = aggregate.lateral_variant_possible
    assert lv([("lateral", "displaced", 25.0, 0), ("central", "normal", 2.0, None)], rules)
    assert not lv([("lateral", "displaced", 35.0, 0), ("central", "normal", 2.0, None)], rules)
    assert not lv([("lateral", "displaced", 25.0, 1), ("lateral", "normal", 2.0, 0)], rules)  # not the most lateral
    assert not lv([("lateral", "displaced", 25.0, 0), ("central", "displaced", 20.0, None)], rules)


def test_reduction_aggregation_worst_case(rules):
    agg = aggregate.reduction_joint
    assert agg({"lateral": "yes", "central": "no"}, rules) == "no"
    assert agg({"lateral": "yes", "central": "not_assessable"}, rules) == "not_assessable"
    assert agg({"lateral": "yes", "central": "not_applicable"}, rules) == "yes"
    assert agg({"central": "not_applicable"}, rules) == "not_applicable"


def test_sagittal_pattern():
    sp = aggregate.sagittal_pattern
    assert sp({"lateral": "displaced", "central": "displaced", "medial": "displaced"}) == "all_displaced"
    assert sp({"lateral": "displaced", "central": "normal", "medial": "normal"}) == "lateral_part"
    assert sp({"lateral": "normal", "central": "displaced", "medial": "displaced"}) == "medial_part"
    assert sp({"lateral": "normal", "central": "displaced", "medial": "normal"}) == "central_only"
    assert sp({"lateral": "normal", "central": "indeterminate", "medial": "normal"}) == "incomplete"
    assert sp({"central": "normal"}) == "incomplete"
