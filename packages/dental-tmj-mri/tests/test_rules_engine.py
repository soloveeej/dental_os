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
    assert rules.version == "0.1.1"
    rules.check()  # raises if any rule is unreachable
    for table in rules.tables.values():
        assert not table.rules[-1].when, f"{table.name}: last rule must be the default"


def test_pending_params_are_null_and_raise(rules):
    pending = rules.pending_params()
    assert {"primary_reference_method", "apex_tolerance_mm", "translation_min_mm",
            "mobility_thresholds", "disc_motion_min_mm", "angle_uncertainty_deg"} <= set(pending)
    for name in pending:
        assert rules.params[name]["value"] is None
        with pytest.raises(ParamPending) as exc:
            rules.param(name)
        assert exc.value.reason == f"param_pending:{name}"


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
    bad["params"]["apex_tolerance_mm"]["value"] = 1.0  # a number without approval
    with pytest.raises(RulesError, match="pending"):
        RuleSet(bad)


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
PROVENANCE_DOMAINS = {"modality_basis"}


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
    d = rules.decide("disc_closed_slice", visibility="visible", pb="method_conflict", iz="between")
    assert d["category"] == "indeterminate"


# ---------------------------------------------------------------- section 4.3
def test_reduction_never_substitutes_no_when_not_assessable(rules):
    for adequate in ("no", "unknown"):
        for iz in rules.domain("iz_criterion"):
            d = rules.decide("reduction_slice", closed="displaced", adequate=adequate, iz_open=iz, disc_moves="unknown")
            assert d["reduction"] == "not_assessable"


def test_reduction_yes_no(rules):
    assert rules.decide("reduction_slice", closed="displaced", adequate="yes", iz_open="between",
                        disc_moves="unknown")["reduction"] == "yes"
    assert rules.decide("reduction_slice", closed="displaced", adequate="yes", iz_open="anterior",
                        disc_moves="unknown")["reduction"] == "no"
    assert rules.decide("reduction_slice", closed="normal", adequate="yes", iz_open="between",
                        disc_moves="unknown")["reduction"] == "not_applicable"
    assert rules.decide("reduction_slice", closed="normal", adequate="yes", iz_open="between",
                        disc_moves="no")["reduction"] == "stuck"


def test_opening_adequacy_uses_image_only_while_mm_threshold_pending(rules):
    tv = criteria.translation_vs_min(12.0, rules)
    assert tv == "param_pending"
    d = rules.decide("opening_adequacy", reaches_posterior_slope="yes", translation=tv)
    assert d["adequate"] == "yes" and "translation_threshold_pending" in d.flags
    d = rules.decide("opening_adequacy", reaches_posterior_slope="no", translation=tv)
    assert d["adequate"] == "no"
    d = rules.decide("opening_adequacy", reaches_posterior_slope="unknown", translation=tv)
    assert d["adequate"] == "unknown"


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
        d = rules.decide("effusion_grade", sequence_ok="yes", larheim=lar)
        assert d["rdc_tmd"] == rdc and d["larheim"] == lar
    d = rules.decide("effusion_grade", sequence_ok="no", larheim="marked")
    assert d["rdc_tmd"] == "not_assessable" and "sequence_missing_t2_closed" in d.flags
    assert rules.decide("effusion_binary", sequence_ok="yes", more_than_line="yes")["binary"] == "present"
    assert rules.decide("effusion_binary", sequence_ok="unknown", more_than_line="yes")["binary"] == "not_assessable"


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


def test_pb_consensus_without_primary_method(rules):
    res = criteria.pb_consensus({"slice_vertical": 20.0, "condyle_eminence_perpendicular": 22.0, "frankfort_perpendicular": None}, rules)
    assert res.criterion == "anterior" and res.method_used == "consensus"
    assert "param_pending:primary_reference_method" in res.reasons
    res = criteria.pb_consensus({"slice_vertical": 14.0, "condyle_eminence_line": 17.0}, rules)
    assert res.criterion == "method_conflict" and "reference_method_sensitive" in res.reasons
    res = criteria.pb_consensus({"slice_vertical": None}, rules)
    assert res.criterion == "not_identified"


def test_translation_category_pending_tolerance(rules):
    cat, reasons = criteria.translation_category(3.0, rules)
    assert cat == "not_assessable" and reasons == ["param_pending:apex_tolerance_mm"]


def test_translation_category_with_approved_tolerance(raw):
    approved = copy.deepcopy(raw)
    approved["params"]["apex_tolerance_mm"].update(value=1.0, status="approved", source="test")
    rs = RuleSet(approved)
    assert criteria.translation_category(-1.5, rs)[0] == "less_than_apex"
    assert criteria.translation_category(0.5, rs)[0] == "to_apex"
    assert criteria.translation_category(1.01, rs)[0] == "beyond_apex"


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
def test_disc_closed_aggregation_worst_case(rules):
    agg = aggregate.disc_closed_joint
    assert agg({"lateral": "displaced", "central": "normal", "medial": "normal"}, rules)[0] == "displaced"
    assert agg({"lateral": "normal", "central": "normal", "medial": "normal"}, rules)[0] == "normal"
    assert agg({"lateral": "not_visible", "central": "normal", "medial": "normal"}, rules) == (
        "indeterminate", ["partially_not_visible"])
    assert agg({"lateral": "not_visible", "central": "not_visible"}, rules)[0] == "not_visible"
    assert agg({"central": "indeterminate", "medial": "normal"}, rules)[0] == "indeterminate"
    assert agg({}, rules)[0] == "not_assessable"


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
