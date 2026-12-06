"""The finding record (brief 5.5; phase 5, docs/phase5.md, section 1; decision Д-141; PLT-FIND-01): each value a lens
asks for, from each accepted result as its module gave it - held to the contract (`findings.yaml`) and to the modules'
own fixtures."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from dentalcase import adapters, case, findings as FD, vocab

from conftest import MODULE_FIXTURES

FIXTURES = {("dental-ceph", "ceph_analysis"): "dental-ceph/adult/ceph.json",
            ("dental-ct", "cbct_analysis"): "dental-ct/research/analysis.json",
            ("dental-ct", "cbct_planner_scan_frame"): "dental-ct/research/planner_scan_frame.json",
            ("dental-seg", "scan_segmentation"): "dental-seg/scan_lower_ortho.json",
            ("dental-photo", "photo_analysis"): "dental-photo/mvp-case-example.json",
            ("dental-tmj-mri", "tmj_findings"): "dental-tmj-mri/tmj_findings.synthetic.json"}


def raw(module: str, kind: str) -> dict:
    return json.loads((MODULE_FIXTURES / FIXTURES[(module, kind)]).read_text(encoding="utf-8"))


def _flat(x) -> list:
    return [y for v in x for y in _flat(v)] if isinstance(x, (list, tuple)) else [x]


def made(module: str, kind: str, doc: dict | None = None) -> list[dict]:
    return FD.extract(module, kind, raw(module, kind) if doc is None else doc)


def one(found: list[dict], quantity: str, **entity) -> dict:
    hits = [f for f in found if f["quantity"] == quantity and all(f["entity"].get(k) == v for k, v in entity.items())]
    assert len(hits) == 1, (quantity, entity, len(hits))
    return hits[0]


# ------------------------------------------------------------------------------------------------- the contract
def test_the_kinds_of_uncertainty_are_the_schemas_and_none_is_renamed_into_a_probability():
    s = json.loads((Path(FD.__file__).parent / "schemas" / "case.schema.json").read_text(encoding="utf-8"))
    kinds = []
    for x in s["$defs"]["finding"]["properties"]["uncertainty"]["items"]["oneOf"]:
        k = x["properties"]["kind"]
        kinds += k.get("enum") or [k["const"]]
    assert sorted(kinds) == sorted(vocab.UNCERTAINTY_KINDS) and not any("prob" in k for k in kinds)


def test_the_kinds_of_entity_are_the_schemas():
    s = json.loads((Path(FD.__file__).parent / "schemas" / "case.schema.json").read_text(encoding="utf-8"))
    assert s["$defs"]["finding"]["properties"]["entity"]["properties"]["kind"]["enum"] == list(vocab.FINDING_ENTITIES)


def test_the_contract_names_each_kind_once_with_its_frame():
    kinds = [(k["module"], k["kind"]) for k in FD.contract()["kinds"]]
    assert len(kinds) == len(set(kinds)) and set(kinds) == set(FD.EXTRACT) == set(FIXTURES)
    assert {k["frame"] for k in FD.contract()["kinds"]} <= set(vocab.FINDING_FRAMES)


# the module's other examples (each read too), and the rows only a test of a changed example makes - each such test
# names its row and follows the module's own code path for it
MORE_FIXTURES = {("dental-ct", "cbct_analysis"): ("dental-ct/blocked/analysis.json", "dental-ct/clinical/analysis.json",
                                                 "dental-ct/small_field/analysis.json",
                                                 "dental-ct/pulp/research/analysis.json",
                                                 "dental-ct/pulp/clinical/analysis.json"),
                 ("dental-seg", "scan_segmentation"): ("dental-seg/scan_upper_edentulous.json",
                                                       "dental-seg/scan_upper_mixed.json"),
                 ("dental-photo", "photo_analysis"): ("dental-photo/extraoral_only.json",
                                                      "dental-photo/intraoral_only.json")}
MADE_BY_A_TEST = {("dental-ct", "cbct_analysis"): {
    "airway": "test_a_part_dental_ct_does_not_give_is_one_finding_with_its_reasons",
    "inventory:unnumbered_teeth_left": "test_dental_ct_teeth_it_leaves_without_a_number_are_said",
    "transverse:upper_minus_lower_furcation_mm": "test_dental_cts_transverse_table_is_read_jaw_by_jaw",
    "transverse:upper_minus_lower_apical_mm": "test_dental_cts_transverse_table_is_read_jaw_by_jaw",
    # its fixtures hold no upper site and no ridge widths that are no table: made by lens 4's test of a changed site
    "implant_site:crest_to_sinus_floor_mm": "test_dental_cts_sites_of_missing_teeth_are_read_site_by_site_as_it_writes_them",
    "implant_site:ridge_width_mm": "test_dental_cts_sites_of_missing_teeth_are_read_site_by_site_as_it_writes_them",
    # its fixtures hold no bridge: made by lens 5's test of a changed table
    "restoration:bridge": "test_dental_cts_restorations_are_read_a_crown_by_its_tooth_a_bridge_and_an_implant_by_their_place",
    # its phantoms hold no root-canal filling: made by lens 6's test of a changed tooth
    "root_filling:extent_mm": "test_dental_cts_root_canal_filling_finding_is_read_as_it_writes_it",
    "root_filling:closest_to_apex_mm": "test_dental_cts_root_canal_filling_finding_is_read_as_it_writes_it"},
    # dental-seg's code and example write no contact yet (ЗК-24): a contact's gap is made by this test
    ("dental-seg", "scan_segmentation"): {
    "contact:gap_mm": "test_dental_segs_crown_surfaces_objects_and_contacts_are_said_per_tooth_as_it_gives_them",
    # its example relates its one object to a numbered tooth; its code relates none (ЗК-26)
    "object": "test_an_object_dental_seg_relates_to_no_numbered_tooth_is_said_and_a_tooths_flags_go_with_it",
    # its code and example write no landmark yet (ЗК-28): a landmark is made by this test
    "tooth:landmark:*": "test_dental_segs_zenith_and_landmarks_are_said_per_tooth_each_by_its_family_given_or_not",
    # its code writes no saddle yet (ЗК-34): a saddle is made by this test
    "edentulous:saddle_length_mm": "test_dental_segs_saddles_are_said_span_by_span_an_empty_list_no_value"}}


@pytest.mark.parametrize("key", sorted(FIXTURES))
def test_every_finding_of_a_module_fixture_is_named_by_the_contract_and_every_row_is_made(key):
    """No quantity outside the contract; no row of it that the module's own examples never give (a row nobody can
    check is no contract) but those a named test makes."""
    module, kind = key
    found = made(module, kind)
    assert found
    for extra in MORE_FIXTURES.get(key, ()):
        more = FD.extract(module, kind, json.loads((MODULE_FIXTURES / extra).read_text(encoding="utf-8")))
        assert FD.problems(module, kind, more) == []
        found += more
    assert [f["quantity"] for f in found if not FD.named(module, kind, f["quantity"])] == []
    patterns = FD.families()[key]["patterns"]
    unmade = [p for p in patterns if not any(FD.named(module, kind, f["quantity"]) and _matches(p, f["quantity"])
                                             for f in found)]
    by_test = MADE_BY_A_TEST.get(key, {})
    assert set(unmade) == set(by_test) and all(name in globals() for name in by_test.values())
    assert {f["frame"] for f in found} == {FD.families()[key]["frame"]}
    assert FD.problems(module, kind, found) == []
    # a value of a form of its own (given, truth, none): in that form, with no unit
    assert not [f for f in found if FD.value_form(module, kind, f["quantity"])
                and not (FD.FORMS[FD.value_form(module, kind, f["quantity"])](f["value"]) and f["unit"] is None)]


def _matches(pattern: str, quantity: str) -> bool:
    a, b = pattern.split(":"), quantity.split(":")
    return len(a) == len(b) and all(x == "*" or x == y for x, y in zip(a, b))


# --------------------------------------------------------------------------------------- as the module gave it
def test_a_part_dental_ct_does_not_give_is_one_finding_with_its_reasons():
    """dental-ct's own marks (its analysis/status.py): `not_assessed[<key>]` nulls a value and says why - on the
    value's entity, on any entity above it, or the file's by the dotted path; `limited[<key>]` keeps it and says why.
    A part it does not give at all is one finding without a value, with its reasons - never left out (H06)."""
    doc = raw("dental-ct", "cbct_analysis")
    doc["structures"]["airway"] = None                   # as its pipeline writes a label map without a pharynx
    doc["structures"]["not_assessed"] = {"airway": ["no_class:pharynx"]}
    air = one(made("dental-ct", "cbct_analysis", doc), "airway")
    assert air["entity"] == {"kind": "structure", "name": "airway"} and air["value"] is None
    assert air["_nulls"]["value"]["codes"] == ["airway=no_class:pharynx"]
    # a tooth whose bone it does not assess: one finding, with its reasons (its own example has one)
    t = next(k for k, x in doc["teeth"].items() if isinstance(x, dict) and x.get("bone") is None)
    bone = one(made("dental-ct", "cbct_analysis", doc), "bone", fdi=int(t))
    assert bone["value"] is None and bone["_nulls"]["value"]["codes"] == [
        f"bone={r}" for r in doc["teeth"][t]["not_assessed"]["bone"]]
    # a whole part of a blocked file: its reasons by the dotted path
    blocked = json.loads((MODULE_FIXTURES / "dental-ct/blocked/analysis.json").read_text(encoding="utf-8"))
    er = one(made("dental-ct", "cbct_analysis", blocked), "eruption")
    assert er["value"] is None and er["_nulls"]["value"]["codes"] == ["eruption=orientation_unconfirmed"]
    # limited above a value - dental-ct's own: on its analysis whose lower jaw borrows the upper's plane its pipeline
    # limits 37's whole bone `dependency:frame_lower` -: the value stays, said with its limit (RC7C-01); not assessed
    # above it (a mark the test plants, with a reason of its own): no value, whatever is there
    doc = ct_fixture("borrowed")
    assert doc["teeth"]["37"]["limited"]["bone"][:1] == ["dependency:frame_lower"]
    level = next(iter(doc["teeth"]["37"]["bone"]["thickness_below_crest"]))
    f = one(made("dental-ct", "cbct_analysis", doc), f"bone_thickness_below_crest:{level}:buccal", fdi=37)
    src = doc["teeth"]["37"]["bone"]["thickness_below_crest"][level]["buccal"]["thickness_mm"]
    assert src is not None and f["value"] == src and "limited.bone=dependency:frame_lower" in f["source_status"]
    doc["teeth"]["37"].setdefault("not_assessed", {})["bone"] = ["a_test_reason"]
    f = one(made("dental-ct", "cbct_analysis", doc), f"bone_thickness_below_crest:{level}:buccal", fdi=37)
    assert f["value"] is None and "bone=a_test_reason" in f["_nulls"]["value"]["codes"]
    # a tooth whose number it limits (the mark planted): said with each of its values
    doc["teeth"]["37"].setdefault("limited", {})["numbering"] = ["qa_limited:numbering_check"]
    f = one(made("dental-ct", "cbct_analysis", doc), "tooth:angulation_deg", fdi=37)
    assert "limited.numbering=qa_limited:numbering_check" in f["source_status"]


def test_dental_ct_teeth_it_leaves_without_a_number_are_said():
    """dental-ct's inventory names the jaws whose teeth it left as one label, without numbers
    (`unnumbered_teeth_left`, its analysis/findings.py: the label names `upper_teeth`, `lower_teeth`): each said."""
    doc = raw("dental-ct", "cbct_analysis")
    doc["inventory"]["unnumbered_teeth_left"] = ["lower_teeth"]
    f = one(made("dental-ct", "cbct_analysis", doc), "inventory:unnumbered_teeth_left")
    assert f["entity"] == {"kind": "jaw", "jaw": "lower"} and f["value"] is True
    assert f["source_status"] == ["label=lower_teeth"]


def test_dental_cts_transverse_table_is_read_jaw_by_jaw():
    """Per jaw its widths and molars' inclination, the difference of the jaws where it gives both
    (`upper_minus_lower_<level>_mm`, its analysis/structures.py), a jaw it leaves out said for each of its values
    (R5-12); a table of marks beside the jaws is no jaw."""
    doc = raw("dental-ct", "cbct_analysis")
    tr = doc["structures"]["transverse"]
    found = made("dental-ct", "cbct_analysis", doc)
    lower = [f for f in found if f["entity"] == {"kind": "jaw", "jaw": "lower"} and f["quantity"].startswith("transverse:")]
    assert len(lower) == 3 and all(f["value"] is None and f["_nulls"]["value"]["codes"] == ["transverse.lower=not_given"]
                                   for f in lower)
    tr["lower"] = {"molars": [46, 36], "inclination_deg": {"46": 3.0, "36": 2.5}, "intermolar_crown_width_mm": 45.1,
                   "alveolar_width_furcation_mm": 60.2, "alveolar_width_apical_mm": 61.0}
    tr["upper_minus_lower_furcation_mm"] = 7.3
    tr["upper_minus_lower_apical_mm"] = 7.3
    tr["not_assessed"] = {"x": ["y"]}
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "transverse:upper_minus_lower_furcation_mm")["value"] == 7.3
    assert one(found, "transverse:upper_minus_lower_apical_mm")["entity"] == {"kind": "structure", "name": "transverse"}
    assert one(found, "transverse:intermolar_crown_width_mm", jaw="lower")["value"] == 45.1
    assert one(found, "transverse:molar_inclination_deg", fdi=36)["value"] == 2.5
    assert FD.problems("dental-ct", "cbct_analysis", found) == []


def test_dental_ct_values_are_its_own_and_none_is_left_out():
    doc = raw("dental-ct", "cbct_analysis")
    found = made("dental-ct", "cbct_analysis")
    t11 = doc["teeth"]["11"]
    assert one(found, "tooth:inclination_deg", fdi=11)["value"] == t11["inclination_deg"]
    assert one(found, "tooth:inclination_deg", fdi=11)["unit"] == "deg"
    for level, sides in t11["bone"]["thickness_below_crest"].items():
        for side in ("buccal", "lingual"):
            f = one(found, f"bone_thickness_below_crest:{level}:{side}", fdi=11)
            assert f["value"] == sides[side]["thickness_mm"]
            if f["value"] is None:      # the module's own reason, never a gap (PLT-H06)
                assert f["_nulls"]["value"]["codes"] == [f"thickness_mm={r}" for r in
                                                        sides[side]["not_assessed"]["thickness_mm"]]
    # every tooth the module gives has its three angles - a tooth's value it did not give stays a finding
    teeth = [k for k, v in doc["teeth"].items() if isinstance(v, dict)]
    for q in FD.CT_TOOTH_ANGLES:
        assert sorted(f["entity"]["fdi"] for f in found if f["quantity"] == f"tooth:{q}") == sorted(map(int, teeth))


def test_dental_ct_verdicts_are_findings_as_the_module_gives_them_and_a_disabled_one_stays_disabled():
    found = made("dental-ct", "cbct_analysis")
    v = one(found, "dehiscence_fenestration:buccal:verdict:dehiscence", fdi=11)
    assert v["value"] is None and v["verdicts"][0]["state"] == "disabled"
    assert "reason=param_pending:dehiscence_cej_margin_mm" in v["verdicts"][0]["codes"]
    assert v["_nulls"]["value"] == {"reason": "not_provided_by_module", "codes": ["verdict=disabled"]}
    air = one(found, "airway:verdict:small_mcsa", name="airway")
    assert air["value"] is None and air["verdicts"][0]["state"] == "disabled"
    assert one(found, "airway:volume_cm3", name="airway")["source_status"] == ["complete_in_fov=true"]
    # every verdict of the file: none enabled - nothing for a draft problem list (Д-143)
    assert {f["verdicts"][0]["state"] for f in found if ":verdict:" in f["quantity"]} == {"disabled"}


def test_a_value_dental_ct_limits_keeps_its_limit_on_the_modules_own_files():
    """R5-06 on dental-ct's own examples: bone thickness at the limit of its ray (at least this thick) and an airway
    the field of view cuts keep their values, each said with its limit - never shown as a plain value."""
    doc = raw("dental-ct", "cbct_analysis")
    side = doc["teeth"]["13"]["bone"]["thickness_below_crest"]["9.0"]["lingual"]
    assert side["limited"] == {"thickness_mm": ["ray_limit"]}            # the example as dental-ct writes it
    f = one(made("dental-ct", "cbct_analysis"), "bone_thickness_below_crest:9.0:lingual", fdi=13)
    assert f["value"] == side["thickness_mm"] and "limited.thickness_mm=ray_limit" in f["source_status"]
    small = json.loads((MODULE_FIXTURES / "dental-ct/small_field/analysis.json").read_text(encoding="utf-8"))
    air = small["structures"]["airway"]
    assert air["complete_in_fov"] is False
    found = made("dental-ct", "cbct_analysis", small)
    for q, reasons in air["limited"].items():
        f = one(found, f"airway:{q}", name="airway")
        assert f["value"] == air[q] and "complete_in_fov=false" in f["source_status"]
        assert [f"limited.{q}={r}" for r in reasons] == [c for c in f["source_status"] if c.startswith("limited.")]


def test_the_plane_dental_ct_measures_the_airways_level_against_is_said():
    """RC7C-02: dental-ct measures the level of the airway's narrowest section against the upper jaw's own plane, else
    the lower jaw's own (its structures.py airway: `frames.get("upper") or frames.get("lower")`) - and names neither.
    The platform names it from the file's frames: on its whole phantom the upper's (`plane=the_upper_jaws_own`), on its
    small field of view - the upper jaw out of it - the lower's (`plane=the_lower_jaws_own`: a lens holds it outside
    habitual occlusion); a level beside no plane the file names (planted: a state it does not write) `plane=not_named`;
    with no plane in either jaw, no level - said why (`plane=none_in_either_jaw`). Its other values name no plane."""
    def level(doc):
        found = made("dental-ct", "cbct_analysis", doc)
        assert not [f for f in found if f["quantity"].startswith("airway:") and f["quantity"] != LEVEL
                    and any(c.startswith("plane=") for c in f["source_status"])]
        return one(found, LEVEL, name="airway")

    LEVEL = "airway:min_area_level_vs_occlusal_plane_mm"
    whole = raw("dental-ct", "cbct_analysis")
    assert isinstance(whole["frames"]["upper"], dict)
    f = level(whole)
    assert f["value"] == whole["structures"]["airway"]["min_area_level_vs_occlusal_plane_mm"]
    assert f["source_status"] == ["complete_in_fov=true", "plane=the_upper_jaws_own"]
    small = json.loads((MODULE_FIXTURES / "dental-ct/small_field/analysis.json").read_text(encoding="utf-8"))
    assert small["frames"]["upper"] is None and isinstance(small["frames"]["lower"], dict)
    f = level(small)
    assert f["value"] == small["structures"]["airway"]["min_area_level_vs_occlusal_plane_mm"]
    assert f["source_status"] == ["complete_in_fov=false", "plane=the_lower_jaws_own"]
    small["frames"]["lower"] = None
    assert level(small)["source_status"] == ["complete_in_fov=false", "plane=not_named"]
    none = ct_fixture("no_plane")
    assert "min_area_level_vs_occlusal_plane_mm" not in none["structures"]["airway"]
    f = level(none)
    assert f["value"] is None and f["_nulls"]["value"]["codes"] == ["plane=none_in_either_jaw"]


def test_a_dental_ct_verdicts_result_is_taken_only_while_it_is_enabled_and_as_what_it_is():
    """R5-16: a verdict's result only while dental-ct enables the verdict; a list of results as whether it holds any,
    with their count (no fenestration and three alike would otherwise read «є»); a table of results as no value - the
    platform's refusal, said so (Д-173: the module gave it) -; the verdict's own reasons kept beside its state."""
    doc = raw("dental-ct", "cbct_analysis")
    node = doc["teeth"]["11"]["bone"]["dehiscence_fenestration"]["buccal"]
    name = "dehiscence_fenestration:buccal:verdict:"
    node["fenestrations"] = [{"x": 1.0}, {"x": 2.0}]
    f = one(made("dental-ct", "cbct_analysis", doc), name + "fenestrations", fdi=11)
    assert f["value"] is None and f["verdicts"][0]["state"] == "disabled"           # disabled: never its result
    node["verdicts"]["fenestrations"] = {"status": "enabled", "params": ["fenestration_min_mm"], "reasons": []}
    f = one(made("dental-ct", "cbct_analysis", doc), name + "fenestrations", fdi=11)
    assert f["value"] is True and "result_items=2" in f["source_status"]
    node["fenestrations"] = []
    f = one(made("dental-ct", "cbct_analysis", doc), name + "fenestrations", fdi=11)
    assert f["value"] is False and "result_items=0" in f["source_status"]
    node["verdicts"]["dehiscence"] = {"status": "enabled", "params": ["dehiscence_cej_margin_mm"], "reasons": []}
    node["dehiscence"] = {"extent_mm": 3.0}
    f = one(made("dental-ct", "cbct_analysis", doc), name + "dehiscence", fdi=11)
    assert f["value"] is None and "result=table" in f["source_status"]
    assert f["_nulls"]["value"] == {"reason": "value_not_taken", "codes": ["verdict=enabled", "value_not_taken"]}
    node["dehiscence"] = True
    node.setdefault("not_assessed", {})["dehiscence"] = ["dependency:crest"]
    f = one(made("dental-ct", "cbct_analysis", doc), name + "dehiscence", fdi=11)
    assert f["value"] is None and f["_nulls"]["value"]["codes"] == ["dehiscence=dependency:crest", "verdict=enabled"]
    assert FD.problems("dental-ct", "cbct_analysis", made("dental-ct", "cbct_analysis", doc)) == []


def test_the_check_of_a_results_findings_names_what_the_case_could_not_hold():
    """`problems`, which the adapter runs before a case is built (the review of phase 5, R5-11): a quantity the
    contract does not name, another frame than the kind's, a tooth of another namespace, a code whose value could be a
    date or a card, a number that is not finite, a text its contract does not take (the case's schema bounds it, the
    screen of notes refuses it: the breakage run of phase 5), a finding the case's schema refuses - each named; the
    modules' own findings none."""
    found = made("dental-ct", "cbct_analysis")
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    good = {k: v for k, v in one(found, "tooth:inclination_deg", fdi=11).items()}
    for change, said in (({"quantity": "tooth:colour"}, "not in the contract"), ({"frame": "scan"}, "frame scan"),
                         ({"entity": {**good["entity"], "namespace": "dental-seg"}}, "namespace"),
                         ({"source_status": ["note=2026-11-30"]}, "note=2026-11-30"),
                         ({"evidence": ["card=4111111111111111"]}, "card=4111111111111111"),
                         ({"verdicts": [{"name": "x", "state": "enabled", "codes": ["seen=30.11.2026"], "values": {},
                                         "text": []}]}, "seen=30.11.2026"),
                         ({"value": float("inf")}, ": value"),
                         ({"value": "seen_30_nov_2026"}, "value 'seen_30_nov_2026'"),
                         ({"entity": {**good["entity"], "fdi": 99}}, "")):
        said_now = FD.problems("dental-ct", "cbct_analysis", [{**copy.deepcopy(good), **change}])
        assert said_now and any(said in x for x in said_now), (change, said_now)


def test_dental_cts_eruption_tooth_and_bone_verdicts_are_findings_held_to_its_contract():
    """The re-check of phase 5 (RC5-03, RC5-11): the verdicts on an erupting tooth (unerupted, Winter's class, Pell and
    Gregory's depth), on a tooth (short root, bone loss) and on its bone (thin bone) are findings of their own, read
    as every dental-ct verdict is - a state the platform does not know refuses the file, a result only while enabled,
    the values its code writes taken as written (findings.yaml `values`), a result in words carried as its lines."""
    doc = raw("dental-ct", "cbct_analysis")
    found = made("dental-ct", "cbct_analysis", doc)
    for q in ("eruption:verdict:status", "eruption:verdict:winter", "eruption:verdict:pell_gregory_depth"):
        f = one(found, q, fdi=38)
        assert f["value"] is None and f["verdicts"][0]["state"] == "disabled", q
    assert one(found, "eruption:tip_below_plane_mm", fdi=38)["verdicts"] == []      # the depth is no verdict's result
    assert one(found, "tooth:verdict:short_root", fdi=11)["verdicts"][0]["state"] == "disabled"
    assert one(found, "bone:verdict:thin_bone", fdi=11)["verdicts"][0]["state"] == "disabled"
    e = doc["structures"]["eruption"]["38"]
    e["verdicts"]["status"]["status"] = "maybe"
    with pytest.raises(FD.UnknownStatus):
        made("dental-ct", "cbct_analysis", doc)
    for name in ("status", "winter", "pell_gregory_depth"):
        e["verdicts"][name] = {"status": "enabled", "params": [], "reasons": []}
    e.update(status=None, winter="inverted / bucco-lingual", pell_gregory_depth="B")
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "eruption:verdict:status", fdi=38)["value"] is None              # enabled, its result not given
    assert one(found, "eruption:verdict:winter", fdi=38)["value"] == "inverted / bucco-lingual"
    assert one(found, "eruption:verdict:pell_gregory_depth", fdi=38)["value"] == "B"
    e.update(status="below the occlusal plane (unerupted, impacted or infra-occluded)", winter="sideways", pell_gregory_depth="D")
    found = made("dental-ct", "cbct_analysis", doc)
    st = one(found, "eruption:verdict:status", fdi=38)
    assert st["value"] is True and "result=text" in st["source_status"]
    assert st["verdicts"][0]["text"] == ["below the occlusal plane (unerupted, impacted or infra-occluded)"]
    for q in ("eruption:verdict:winter", "eruption:verdict:pell_gregory_depth"):    # no value its code writes
        d = one(found, q, fdi=38)
        assert d["value"] is None and d["_nulls"]["value"]["reason"] == "value_not_taken", q
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    t = doc["teeth"]["11"]
    t["verdicts"]["short_root"]["status"] = "enabled"
    t["short_root"] = True
    t["bone"]["verdicts"]["thin_bone"]["status"] = "enabled"
    t["bone"]["thin_bone"] = [["buccal", 3.0, 0.4], ["lingual", 6.0, 0.3]]
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "tooth:verdict:short_root", fdi=11)["value"] is True
    thin = one(found, "bone:verdict:thin_bone", fdi=11)
    assert thin["value"] is True and "result_items=2" in thin["source_status"]


def test_dental_cephs_rule_results_are_taken_as_its_code_writes_them_and_its_words_carried():
    """RC5-04, RC5-10: dental-ceph's sagittal class is `class_I`, `class_II`, `class_III` or `conflict` (its
    measure.py) - taken as written once the rule is enabled; anything else is the platform's refusal, never said as
    the module's; the norm's source, population and note and the rule's own note travel as screened lines."""
    doc = raw("dental-ceph", "ceph_analysis")
    rule = doc["interpretation"]["rules"]["sagittal_class"]
    note = rule.get("note_uk")
    f = one(made("dental-ceph", "ceph_analysis", doc), "rule:sagittal_class")
    assert note and f["verdicts"][0]["text"] == [note]
    rule.update(enabled=True)
    for result in ("class_I", "class_II", "class_III", "conflict"):
        rule["result"] = result
        f = one(made("dental-ceph", "ceph_analysis", doc), "rule:sagittal_class")
        assert f["value"] == result, result
    rule["result"] = "Petrenko"
    f = one(made("dental-ceph", "ceph_analysis", doc), "rule:sagittal_class")
    assert f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken"
    m = next(x for x in doc["measurements"].values() if x["norm"].get("note_uk"))
    key = next(k for k, x in doc["measurements"].items() if x is m)
    norm = one(made("dental-ceph", "ceph_analysis", doc), f"measurement:{key}")["verdicts"][0]
    assert m["norm"]["note_uk"] in norm["text"]
    # its population: the words as written - `redacted` where they could carry a date (a doctor's message «30.10») -,
    # and its age band and whether the patient is inside it as codes
    key, m = next((k, x) for k, x in doc["measurements"].items() if x["norm"].get("population_uk"))
    f = one(made("dental-ceph", "ceph_analysis", doc), f"measurement:{key}")
    assert "redacted" in f["verdicts"][0]["text"] and "30.10" in m["norm"]["population_uk"]
    assert f"population.patient={m['norm']['population']['patient']}" in f["source_status"]
    assert any(c.startswith("population.age_years=") for c in f["source_status"])


def test_a_modules_codes_and_words_that_could_carry_a_date_or_a_number_are_redacted():
    """RC5-07: a date in words, in Roman numerals or spaced, and digits grouped like a card's or a phone's, in any code
    or line of a module's words, are `redacted` - a hash (its own reference), a literature year or a measurement in its
    words are not."""
    doc = raw("dental-ct", "cbct_analysis")
    v = doc["teeth"]["11"]["bone"]["dehiscence_fenestration"]["buccal"]["verdicts"]["dehiscence"]
    v["reasons"] = ["seen_30_nov_2026_by_petrenko", "card_4111_1111_1111_1111", "param_pending:dehiscence_cej_margin_mm"]
    f = one(made("dental-ct", "cbct_analysis", doc), "dehiscence_fenestration:buccal:verdict:dehiscence", fdi=11)
    assert f["verdicts"][0]["codes"].count("reason=redacted") == 2
    assert "reason=param_pending:dehiscence_cej_margin_mm" in f["verdicts"][0]["codes"]
    ceph = raw("dental-ceph", "ceph_analysis")
    ceph["measurements"]["SNA"]["norm"]["source"] = "Petrenko clinic, checked Nov 30, 2026"
    ceph["measurements"]["SNB"]["norm"]["source"] = "card 4111 1111 1111 1111"
    ceph["measurements"]["ANB"]["norm"]["source"] = "Steiner 1953 (130 чи 131° — звірити); Downs 1948 — окремо"
    ceph["measurements"]["SNA"]["flags"] = ["seen_30_nov_2026_by_petrenko", "low_confidence"]   # the module's status
    found = made("dental-ceph", "ceph_analysis", ceph)
    assert {"flag=redacted", "flag=low_confidence"} <= set(one(found, "measurement:SNA")["source_status"])
    assert one(found, "measurement:SNA")["verdicts"][0]["text"][0] == "redacted"
    assert one(found, "measurement:SNB")["verdicts"][0]["text"][0] == "redacted"
    assert one(found, "measurement:ANB")["verdicts"][0]["text"][0].startswith("Steiner 1953")
    photo = raw("dental-photo", "photo_analysis")
    p = next(x for x in photo["parameters"] if (x.get("evidence") or {}).get("landmarks"))
    p["evidence"]["landmarks"][0]["name"] = "Petrenko_checked_30_November_2026"
    found = made("dental-photo", "photo_analysis", photo)
    assert any(e == "landmark=redacted" for f in found for e in f["evidence"])
    assert all(FD.problems(m, k, made(m, k, d)) == [] for m, k, d in (
        ("dental-ct", "cbct_analysis", doc), ("dental-ceph", "ceph_analysis", ceph), ("dental-photo", "photo_analysis", photo)))
    # a value of the platform's own screen fails its check too, as a stored document's would - a code, or a line of
    # the module's words
    bad = copy.deepcopy(one(found, "parameter:smile.lip_line"))
    bad["source_status"] = ["status=seen_30_nov_2026"]
    assert FD.problems("dental-photo", "photo_analysis", [bad])
    words = copy.deepcopy(one(made("dental-ceph", "ceph_analysis", ceph), "measurement:ANB"))
    assert FD.problems("dental-ceph", "ceph_analysis", [words]) == []
    words["verdicts"][0]["text"] = ["checked Nov 30, 2026"]
    assert FD.problems("dental-ceph", "ceph_analysis", [words]) == ["0: words"]


def _winter_angle(analysis: dict, fdi: int) -> float:
    """A third molar's angle against its second molar as Д-258 defines dental-ct's `winter_angle_deg` - from the same
    file's other numbers: each axis's angle from the jaw's occlusal direction (root to crown: the plane's superior normal
    for the lower jaw, its opposite for the upper) towards mesial (from the third molar's crown centre to its second
    molar's, in the occlusal plane), the third molar's less the second's."""
    import math

    def unit(v):
        n = math.sqrt(sum(x * x for x in v))
        return [x / n for x in v]

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b))

    t8, t7 = analysis["teeth"][str(fdi)], analysis["teeth"][str(fdi - 1)]
    jaw = "upper" if fdi // 10 in (1, 2) else "lower"
    o = [x * (1 if jaw == "lower" else -1) for x in analysis["frames"][jaw]["normal_superior"]]
    md = unit([a - b for a, b in zip(t7["crown_center"], t8["crown_center"])])
    md = unit([m - x * dot(md, o) for m, x in zip(md, o)])
    ang = [math.degrees(math.atan2(dot(a, md), dot(a, o))) for a in (t8["axis"], t7["axis"])]
    return ang[0] - ang[1]


def test_a_third_molars_angle_is_read_with_its_definition_held_to_dental_cts_own_numbers():
    """Д-258 (lens 7, S-3; lens 1, O-11): dental-ct's angle of a third molar against its second molar (its
    eruption_status's `winter_angle_deg`) is a finding with its unit, its definition as codes - held to dental-ct's own
    numbers: recomputed by that definition from the same file's axes, crown centres and plane, in each of its analyses
    of its phantom among the fixtures, it is the angle dental-ct writes - and named with the second molar it rests on.
    That its sign is the one its Winter classes read as mesioangular is held by the repository's test of its code. (Its
    phantom has a lower third molar alone: the upper jaw's occlusal direction - the plane's superior normal reversed -
    is dental-ct's frame.py convention, read from its code, held by no output of it.)"""
    seen = 0
    for path in sorted(MODULE_FIXTURES.glob("dental-ct/**/analysis.json")):
        analysis = json.loads(path.read_text(encoding="utf-8"))
        found = FD.extract("dental-ct", "cbct_analysis", analysis)
        for key, e in sorted(((analysis.get("structures") or {}).get("eruption") or {}).items()):
            if "winter_angle_deg" not in e:
                continue
            a = one(found, "eruption:winter_angle_deg", fdi=int(key))
            assert (a["value"], a["unit"]) == (e["winter_angle_deg"], "deg"), path
            assert a["source_status"] == [
                "basis=its_axis_projected_on_the_occlusal_mesial_plane_from_occlusal_towards_mesial_less_its_second_molars",
                "sign=positive_mesially_as_its_winter_classes_read_it", f"measured_against={int(key) - 1}"], path
            assert abs(_winter_angle(analysis, int(key)) - a["value"]) <= 0.5, (path, key)
            seen += 1
    assert seen >= 5            # every analysis of the phantom lists its 38 (research, clinical, small field, pulp x2)


def ct_fixture(variant: str) -> dict:
    """dental-ct's own analysis of a variant of its phantom (scripts/make_module_fixtures.py, CT_VARIANTS: made by its
    own commands - lens 7, RC7-01)."""
    return json.loads((MODULE_FIXTURES / f"dental-ct/{variant}/analysis.json").read_text(encoding="utf-8"))


def test_every_third_molar_of_dental_cts_eruption_table_is_said_and_one_it_does_not_list_too():
    """Д-258, R7-02, R7-03, R7-06, RC7-01: on dental-ct's own analyses of variants of its phantom, each state as its
    code writes it - 38 erupted without its second molar (the fixture `third_molars`): listed with its canal alone, its
    depth said as lying no deeper than its listing depth, its angle, class and depth with no_entry; 28 without its
    second molar, not deep: not listed - its three values said, no reason but its absence; the lower jaw with 37 and 38
    alone (`borrowed`): its plane borrowed, 38's depth with its limits, its angle, class and depth with no_entry,
    dental-ct's flag and why (measured in its jaw's own plane alone); 17, 27, 37 and 38 alone (`no_plane`): no plane,
    an empty table - 38's three values said with the tooth's own reasons for a missing distance to its plane. A deep
    tooth that is no third molar: its depth and its status, no angle. An entry that is no entry refused."""
    def why(f):
        return f["_nulls"]["value"]["codes"]

    third = ("eruption:winter_angle_deg", "eruption:verdict:winter", "eruption:verdict:pell_gregory_depth")
    names = {"eruption:winter_angle_deg": "winter_angle_deg", "eruption:verdict:winter": "winter",
             "eruption:verdict:pell_gregory_depth": "pell_gregory_depth"}
    # 38 erupted without 37, 28 without 27
    doc = ct_fixture("third_molars")
    assert "37" not in doc["teeth"] and "27" not in doc["teeth"] and set(doc["structures"]["eruption"]) == {"38"}
    found = made("dental-ct", "cbct_analysis", doc)
    tip = one(found, "eruption:tip_below_plane_mm", fdi=38)
    assert tip["value"] is None and why(tip) == [
        "tip_below_plane_mm=given_only_deeper_than_below_plane_skip_mm_or_impacted_depth_mm"]
    assert not [f for f in found if f["entity"].get("fdi") == 38 and f["quantity"] == "eruption:verdict:status"]
    for quantity in third:
        assert why(one(found, quantity, fdi=38)) == [f"eruption.{names[quantity]}=no_entry"], quantity
        assert why(one(found, quantity, fdi=28)) == ["eruption.28=no_entry"], quantity
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    # the lower jaw's plane borrowed
    doc = ct_fixture("borrowed")
    assert doc["frames"]["lower"] is None and doc["teeth"]["38"]["frame_borrowed"] is True
    found = made("dental-ct", "cbct_analysis", doc)
    for quantity in third:
        f = one(found, quantity, fdi=38)
        assert f["value"] is None and why(f) == [f"eruption.{names[quantity]}=no_entry", "frame_borrowed=lower",
                                                 "measured_in=its_jaws_own_plane_alone"], quantity
    tip = one(found, "eruption:tip_below_plane_mm", fdi=38)
    assert tip["value"] == doc["structures"]["eruption"]["38"]["tip_below_plane_mm"] and tip["source_status"] == [
        "limited.tip_below_plane_mm=dependency:frame_lower", "limited.tip_below_plane_mm=param_pending:min_teeth_plane"]
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    # no plane at all
    doc = ct_fixture("no_plane")
    assert doc["structures"]["eruption"] == {} and not doc["frames"].get("upper") and not doc["frames"].get("lower")
    found = made("dental-ct", "cbct_analysis", doc)
    for quantity in third:
        f = one(found, quantity, fdi=38)
        assert f["value"] is None and why(f) == ["eruption.38=no_entry", "tip_to_occlusal_plane_mm=dependency:occlusal_plane",
                                                 "tip_to_occlusal_plane_mm=param_pending:min_teeth_plane"], quantity
    assert not [f for f in found if f["quantity"] == "eruption:tip_below_plane_mm"]
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    # a deep tooth that is no third molar, as eruption_status writes it: its depth and its status, no angle
    doc = raw("dental-ct", "cbct_analysis")
    doc["teeth"]["14"]["tip_to_occlusal_plane_mm"] = -5.2
    doc["structures"]["eruption"]["14"] = {"tip_below_plane_mm": 5.2, "verdicts": {"status": {
        "status": "disabled", "params": ["impacted_depth_mm"], "reasons": ["param_pending:impacted_depth_mm"]}},
        "status": None}
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "eruption:tip_below_plane_mm", fdi=14)["value"] == 5.2
    assert one(found, "eruption:verdict:status", fdi=14)["verdicts"][0]["state"] == "disabled"
    assert not [f for f in found if f["entity"].get("fdi") == 14 and f["quantity"] in third]
    # (a state eruption_status does not write - a tooth that is no third molar listed without its depth: never said as
    # lying no deeper, its listing says it is deep: R7-06)
    del doc["structures"]["eruption"]["14"]["tip_below_plane_mm"]
    assert why(one(made("dental-ct", "cbct_analysis", doc), "eruption:tip_below_plane_mm", fdi=14)) == []
    # (an entry that is no entry: the platform's refusal, said)
    doc = raw("dental-ct", "cbct_analysis")
    doc["structures"]["eruption"]["38"] = [9.1]
    found = made("dental-ct", "cbct_analysis", doc)
    bad = one(found, "eruption", fdi=38)
    assert bad["_nulls"]["value"] == {"reason": "value_not_taken", "codes": ["eruption.38=not_an_entry", "value_not_taken"]}
    assert FD.problems("dental-ct", "cbct_analysis", found) == []


def test_a_roots_distance_dental_ct_measures_from_the_whole_tooth_is_said_so():
    """RC7-02, RC7C-03: dental-ct measures a root's distance to the canal or the sinus, and the roots' proximity of a
    pair, on the root below the crest - and on the whole tooth, crown included, where it has no crest for it (its
    structures.py _root_points, teeth.py root_mask: `_crest_t` none), which no mark of its own says. On its analysis with
    no plane at all (no crest anywhere) each tooth's distance to the canal (37, 38) or the sinus (17, 27) and its
    relation are said with it (`measured_from=the_whole_tooth_no_crest`), and the pair 37-38's proximity per tooth
    (`measured_from_the_whole_tooth=<n>`), its verdict too - 37 and 38, whole, come closer than the resolution: their
    crowns' contact would read as the roots' possible contact but for this -; its apex's distance - from the apex - is
    not. Per tooth: on its analysis with planes, a crest found for every tooth, no value is - and with no crest found for
    16 alone (planted: a state its teeth.py writes where it finds none), 16's values alone, and of a pair 16's number
    alone."""
    found = made("dental-ct", "cbct_analysis", ct_fixture("no_plane"))
    for fdi, structure in ((37, "canal"), (38, "canal"), (17, "sinus"), (27, "sinus")):
        dist = one(found, f"root_to_{structure}:min_root_distance_mm", fdi=fdi)
        assert dist["value"] is not None and dist["source_status"][-1:] == ["measured_from=the_whole_tooth_no_crest"], fdi
        relation = one(found, f"root_to_{structure}:verdict:relation", fdi=fdi)
        assert "measured_from=the_whole_tooth_no_crest" in relation["source_status"], fdi
        assert "measured_from=the_whole_tooth_no_crest" not in one(
            found, f"root_to_{structure}:apex_distance_mm", fdi=fdi)["source_status"], fdi
    pair = [f for f in found if f["entity"].get("kind") == "tooth_pair" and f["quantity"].startswith("root_proximity")
            and {f["entity"]["fdi"], f["entity"]["fdi2"]} == {37, 38}]
    assert {f["quantity"] for f in pair} == {"root_proximity:min_root_distance_mm", "root_proximity:at_height_above_apex_mm",
                                             "root_proximity:verdict:proximity"}
    for f in pair:
        assert {"measured_from_the_whole_tooth=37", "measured_from_the_whole_tooth=38"} <= set(f["source_status"]), f
    below = next(f for f in pair if f["quantity"] == "root_proximity:min_root_distance_mm")
    assert below["value"] is None and "measured_from_the_whole_tooth=38" in below["_nulls"]["value"]["codes"]

    def said(fs):
        return [f for f in fs if any(c.startswith(("measured_from=", "measured_from_the_whole_tooth="))
                                     for c in f["source_status"] + f["_nulls"].get("value", {}).get("codes", []))]
    for variant in ("research", "borrowed", "third_molars"):
        doc = raw("dental-ct", "cbct_analysis") if variant == "research" else ct_fixture(variant)
        assert all(t.get("crest") is not None for t in doc["teeth"].values()), variant
        assert not said(made("dental-ct", "cbct_analysis", doc)), variant
    doc = raw("dental-ct", "cbct_analysis")
    doc["teeth"]["16"]["crest"] = None
    found = made("dental-ct", "cbct_analysis", doc)
    whole = said(found)
    assert {(f["quantity"], f["entity"].get("fdi"), f["entity"].get("fdi2")) for f in whole} == {
        ("root_to_sinus:min_root_distance_mm", 16, None), ("root_to_sinus:verdict:relation", 16, None)} | {
        (q, a, b) for e in doc["pairs"]["root_proximity"] if 16 in e["pair"] for a, b in [e["pair"]]
        for q in ("root_proximity:min_root_distance_mm", "root_proximity:at_height_above_apex_mm",
                  "root_proximity:verdict:proximity")}
    assert all("measured_from_the_whole_tooth=16" in f["source_status"] and not [
        c for c in f["source_status"] if c.startswith("measured_from_the_whole_tooth=") and c[-2:] != "16"]
        for f in whole if f["entity"]["kind"] == "tooth_pair")


def test_a_jaw_whose_plane_dental_ct_borrows_has_no_transverse_table_and_it_says_why():
    """RC7-03, RC7C-03, RC7C-04: dental-ct measures a jaw's transverse table in the jaw's own plane alone (its
    structures.py transverse: `frames`): on its analysis whose lower jaw borrows the upper's plane, the lower jaw's
    widths are said not given with its flag and why (`frame_borrowed=lower`, `measured_in=its_jaws_own_plane_alone`) -
    the upper jaw's, its own plane but 26 missing, without them; a jaw it leaves out for another reason (its first molars
    missing: `third_molars`) is said without them; with no plane at all (`no_plane`), each jaw's with the reasons its
    teeth carry for a missing distance to a plane."""
    def codes(variant):
        found = made("dental-ct", "cbct_analysis", ct_fixture(variant))
        out = {}
        for f in found:
            if f["quantity"].startswith("transverse:") and f["entity"].get("kind") == "jaw" and f["value"] is None:
                out.setdefault(f["entity"]["jaw"], set()).add(tuple(f["_nulls"]["value"]["codes"]))
        return out
    assert codes("borrowed") == {
        "lower": {("transverse.lower=not_given", "frame_borrowed=lower", "measured_in=its_jaws_own_plane_alone")},
        "upper": {("transverse.upper=not_given",)}}
    assert codes("third_molars") == {"lower": {("transverse.lower=not_given",)}}            # the upper's given
    plane = ("tip_to_occlusal_plane_mm=dependency:occlusal_plane", "tip_to_occlusal_plane_mm=param_pending:min_teeth_plane",
             "measured_in=its_jaws_own_plane_alone")
    assert codes("no_plane") == {jaw: {(f"transverse.{jaw}=not_given",) + plane} for jaw in ("upper", "lower")}


def test_a_table_beside_the_teeth_is_no_tooth():
    """RC5-05: a key of dental-ct's table of teeth or of its eruption table that is no tooth's number (a table of marks)
    gives no finding and stops nothing."""
    doc = raw("dental-ct", "cbct_analysis")
    doc["teeth"]["marks"] = {"bone": {"thickness_below_crest": {}}, "angulation_deg": 1.0}
    doc["structures"]["eruption"]["marks"] = {"tip_below_plane_mm": 2.0, "verdicts": {}}
    found = made("dental-ct", "cbct_analysis", doc)
    assert found and all(f["entity"].get("fdi") is None or isinstance(f["entity"]["fdi"], int) for f in found)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []


def test_dental_ceph_measurements_carry_the_modules_norm_with_its_unconfirmed_threshold():
    doc = raw("dental-ceph", "ceph_analysis")
    found = made("dental-ceph", "ceph_analysis")
    sna = one(found, "measurement:SNA", kind="profile")
    assert (sna["value"], sna["unit"]) == (doc["measurements"]["SNA"]["value"], "deg")
    norm = sna["verdicts"][0]
    assert norm["name"] == "norm" and norm["state"] == doc["measurements"]["SNA"]["norm"]["status"]
    src = doc["measurements"]["SNA"]["norm"]
    assert "threshold_confirmed=false" in norm["codes"] and f"verify={str(src['verify']).lower()}" in norm["codes"]
    assert norm["text"] == [src["source"]]                   # its source in its own words, not a mangled code
    # its numbers as numbers, never screened away as a code would be (a long decimal is no card number)
    assert norm["values"] == {k: src[k] for k in ("z", "deviation", "threshold")}
    assert not any("redacted" in c for f in found for v in f["verdicts"] for c in v["codes"])
    doc["measurements"]["SNA"]["norm"].update(z=None, deviation=None)
    norm = one(made("dental-ceph", "ceph_analysis", doc), "measurement:SNA")["verdicts"][0]
    assert norm["values"] == {"threshold": src["threshold"]} and {"z=null", "deviation=null"} <= set(norm["codes"])
    assert sna["uncertainty"] == [] and "uncertainty=not_estimated" in sna["source_status"]
    assert sna["evidence"] == [f"point={x}" for x in doc["measurements"]["SNA"]["points_used"]]
    assert f"definition_verify={str(doc['measurements']['SNA']['definition_verify']).lower()}" in sna["source_status"]
    rules = [f for f in found if f["quantity"].startswith("rule:")]
    assert sorted(f["quantity"] for f in rules) == ["rule:incisors", "rule:sagittal_class", "rule:vertical_type"]
    assert all(f["value"] is None and f["verdicts"][0]["state"] == "disabled" for f in rules)


def test_a_ceph_interval_is_taken_only_where_the_module_says_its_uncertainty_holds():
    doc = raw("dental-ceph", "ceph_analysis")
    m = doc["measurements"]["SNA"]
    m["uncertainty"] = {"status": "ok", "ci95": [80.5, 83.5]}
    assert one(made("dental-ceph", "ceph_analysis", doc), "measurement:SNA")["uncertainty"] == [
        {"kind": "ci95", "low": 80.5, "high": 83.5}]
    m["uncertainty"] = {"status": "unstable", "ci95": [70.0, 95.0]}      # the module's own word: not to be taken
    f = one(made("dental-ceph", "ceph_analysis", doc), "measurement:SNA")
    assert f["uncertainty"] == [] and "uncertainty=unstable" in f["source_status"]


def test_a_ceph_range_over_an_unknown_side_and_the_measurements_own_marks_are_carried():
    """dental-ceph's 95 % range over the unknown side of a point of one contour (`single_contour.range95`), the flags
    and the doubts it writes on a measurement and its norm: each carried as it gives them (the review of phase 5, R5-07)."""
    doc = raw("dental-ceph", "ceph_analysis")
    m = doc["measurements"]["Wits"]
    f = one(made("dental-ceph", "ceph_analysis", doc), "measurement:Wits")
    lo, hi = m["single_contour"]["range95"]
    assert {"kind": "range95", "low": lo, "high": hi} in f["uncertainty"]
    assert {f"flag={x}" for x in m["flags"]} <= set(f["source_status"])
    norm = f["verdicts"][0]
    assert {"verify=true", f"reason={m['norm']['reason']}", "z=null"} <= set(norm["codes"])
    m["norm"]["z_range"] = [-1.25, 0.75]
    norm = one(made("dental-ceph", "ceph_analysis", doc), "measurement:Wits")["verdicts"][0]
    assert norm["values"]["z_range_low"] == -1.25 and norm["values"]["z_range_high"] == 0.75


def test_a_value_is_taken_only_where_its_module_says_it_gave_one():
    """A hidden ceph measurement, a photo parameter not determined, a joint's aspect the MRI module did not assess, a
    dental-seg metric without its status: no value, whatever the file holds beside it - said with the module's own
    status (in a lens: «не оцінено»)."""
    doc = raw("dental-ceph", "ceph_analysis")
    doc["measurements"]["SNA"].update(status="hidden_uncertain_landmark", hidden_reason="A")
    # an interval or range beside a value not given is no uncertainty of anything (the review of phase 5, B8)
    doc["measurements"]["SNA"].update(uncertainty={"status": "ok", "ci95": [80.5, 83.5]},
                                      single_contour={"range95": [79.0, 85.0]})
    f = one(made("dental-ceph", "ceph_analysis", doc), "measurement:SNA")
    assert f["value"] is None and f["uncertainty"] == []
    assert f["_nulls"]["value"]["codes"] == ["status=hidden_uncertain_landmark", "hidden_reason=A"]

    doc = raw("dental-photo", "photo_analysis")
    p = next(x for x in doc["parameters"] if x["key"] == "face.chin_deviation")
    assert one(made("dental-photo", "photo_analysis", doc), "parameter:face.chin_deviation")["value"] is not None
    p["status"] = "not_applicable"
    f = one(made("dental-photo", "photo_analysis", doc), "parameter:face.chin_deviation")
    assert f["value"] is None and f["_nulls"]["value"]["codes"] == ["status=not_applicable"]

    # the MRI module's own example: the right joint's osseous findings `not_implemented`, a category beside it
    found = made("dental-tmj-mri", "tmj_findings")
    f = one(found, "osseous:djd_category", side="R")
    assert f["value"] is None and f["_nulls"]["value"]["codes"] == [
        "status=not_implemented", *(f"reason={r}" for r in next(
            j for j in raw("dental-tmj-mri", "tmj_findings")["joints"] if j["side"] == "R")["osseous"]["reasons"])]
    assert one(found, "osseous:djd_category", side="L")["value"] == "indeterminate"

    doc = raw("dental-seg", "scan_segmentation")
    t = doc["teeth"][0]
    t["mesiodistal_width_mm"].update(value=7.1, status=None, ci95=[6.9, 7.3])
    f = one(made("dental-seg", "scan_segmentation", doc), "tooth:mesiodistal_width_mm", fdi=t["fdi"])
    assert f["value"] is None and f["uncertainty"] == []
    t["mesiodistal_width_mm"]["status"] = "estimated"
    f = one(made("dental-seg", "scan_segmentation", doc), "tooth:mesiodistal_width_mm", fdi=t["fdi"])
    assert f["value"] == 7.1 and "status=estimated" in f["source_status"]
    assert f["uncertainty"] == [{"kind": "ci95", "low": 6.9, "high": 7.3}]


def test_the_photo_modules_flag_is_its_verdict_and_a_typed_value_says_so():
    doc = raw("dental-photo", "photo_analysis")
    p = next(x for x in doc["parameters"] if x["key"] == "face.chin_deviation")
    f = one(made("dental-photo", "photo_analysis", doc), "parameter:face.chin_deviation")
    assert f["verdicts"] == [{"name": "flag", "state": "not_evaluated", "codes": [], "values": {}, "text": []}]
    assert "value_source=computed" in f["source_status"]
    p.update(flag="outside_norm", value_source="doctor_typed")
    f = one(made("dental-photo", "photo_analysis", doc), "parameter:face.chin_deviation")
    assert f["verdicts"] == [{"name": "flag", "state": "outside_norm", "codes": [], "values": {}, "text": []}]
    assert "value_source=doctor_typed" in f["source_status"]


def test_a_structure_the_findings_contract_cannot_read_refuses_the_file_and_never_stops_the_case():
    """The adapter reads a result's findings with the file: a table where the module writes one, a list instead, is
    a structure the contract does not describe - refused (`schema_invalid`, `findings`), never a crash of the build."""
    doc = raw("dental-ct", "cbct_analysis")
    good = adapters.read_bytes("dental-ct", json.dumps(doc).encode())
    assert good.accepted and good.findings == made("dental-ct", "cbct_analysis")
    key = next(k for k, t in doc["teeth"].items() if isinstance(t, dict) and t.get("bone"))
    doc["teeth"][key]["bone"]["thickness_below_crest"] = ["3.0"]
    read = adapters.read_bytes("dental-ct", json.dumps(doc).encode())
    assert not read.accepted and read.rejection == {"code": "schema_invalid", "codes": ["findings"]}
    assert read.findings == []


@pytest.mark.parametrize("change, code", [
    (lambda d: d["teeth"]["11"]["bone"]["dehiscence_fenestration"]["buccal"]["verdicts"]["dehiscence"].update(
        status="disabled/pending"), "unknown_status"),                    # a state the case's schema cannot hold
    (lambda d: d["teeth"]["11"]["bone"]["dehiscence_fenestration"]["buccal"]["verdicts"].update(
        {"dehiscence=x": {"status": "disabled", "params": [], "reasons": []}}), "schema_invalid"),   # a name
    (lambda d: d["structures"]["transverse"]["upper"]["inclination_deg"].update({"99": 1.0}), "schema_invalid"),
    (lambda d: d["teeth"]["11"]["bone"]["dehiscence_fenestration"]["buccal"]["verdicts"]["dehiscence"].update(
        status="maybe"), "unknown_status"),                               # a state the platform does not know
])
def test_a_finding_the_case_could_not_hold_refuses_its_file_and_never_stops_the_case(tmp_path, change, code):
    """The review of phase 5 (R5-11): a finding the case document's schema would refuse - a verdict's state or name
    that is no code, a tooth number no tooth has - refuses its module's file at the adapter, as any other structure
    its contract does not describe; a verdict state the platform does not know stops its intake (brief 5.5). The case
    is built all the same, without that result."""
    from dentalcase import build, synthetic

    doc = raw("dental-ct", "cbct_analysis")
    change(doc)
    read = adapters.read_bytes("dental-ct", json.dumps(doc).encode())
    assert not read.accepted and read.rejection == {"code": code, "codes": ["findings"]}
    m = synthetic.lay_out(tmp_path, ("cbct", "ceph"))
    path = next(r["path"] for s in m["studies"] for r in s["results"] if r["module"] == "dental-ct")
    (tmp_path / path).write_text(json.dumps(doc), encoding="utf-8")
    built = build.build(m, tmp_path)
    assert case.problems(built) == []
    ct = next(r for r in built["module_results"] if r["path"] == path)
    assert not ct["accepted"] and ct["rejection"]["code"] == code
    assert not [f for f in built["findings"] if f["result_id"] == ct["result_id"]]
    assert [f for f in built["findings"] if f["quantity"].startswith("measurement:")]       # the others are taken


def test_dental_seg_values_it_does_not_give_yet_are_findings_with_its_reasons():
    found = made("dental-seg", "scan_segmentation")
    # its example gives no measurement yet; whether the jaw has teeth it does say, and what of a crown it gives (lens 2)
    given = ("edentulous:state", "tooth:crown_mesh", "tooth:gingival_margin", "tooth:restoration", "tooth:eruption",
             "tooth:object")
    assert found and all(f["value"] is None for f in found if f["quantity"] not in given)
    assert one(found, "edentulous:state")["value"] == "none"
    w = one(found, "tooth:mesiodistal_width_mm", fdi=41)
    assert w["unit"] == "mm" and "value=requires_landmarks" in w["_nulls"]["value"]["codes"]
    occ = one(found, "occlusion", kind="arch")
    assert occ["_nulls"]["value"]["codes"] == ["occlusion=single_arch_document"]


def test_an_arch_the_module_does_not_give_says_its_own_reason_and_an_edentulous_jaw_says_so():
    doc = json.loads((MODULE_FIXTURES / "dental-seg/scan_upper_edentulous.json").read_text(encoding="utf-8"))
    found = made("dental-seg", "scan_segmentation", doc)
    assert one(found, "edentulous:state")["value"] == "complete"
    assert not [f for f in found if f["entity"]["kind"] == "tooth"]          # no tooth to measure
    for name in FD.SEG_ARCH:
        assert one(found, f"arch:{name}")["_nulls"]["value"]["codes"] == ["arch=edentulous_site"]


def test_dental_photo_parameters_keep_their_interval_and_reliability():
    doc = raw("dental-photo", "photo_analysis")
    found = made("dental-photo", "photo_analysis")
    src = next(p for p in doc["parameters"] if p["key"] == "smile.midline.upper_to_facial_offset")
    f = one(found, "parameter:smile.midline.upper_to_facial_offset", kind="smile")
    assert (f["value"], f["unit"]) == (src["value"], "mm")
    # its interval, and its spread of samples (`confidence`: the share of its samples within the tolerance of their
    # median - its own schema: "not a calibrated probability of being right"), never renamed into a probability
    assert f["uncertainty"] == [{"kind": "ci95", "low": src["value_ci95"][0], "high": src["value_ci95"][1]},
                                {"kind": "sample_spread", "value": src["confidence"]}]
    assert {"reliability_class=reliable", f"laterality={src['laterality']}"} <= set(f["source_status"])
    assert f["evidence"][0] == f"image={src['source_image_ids'][0]}" and any(
        e.startswith("landmark=") for e in f["evidence"])
    undetermined = [f for f in found if f["value"] is None]
    assert [f["quantity"] for f in undetermined] == ["parameter:smile.midline.angulation"]
    p = next(p for p in doc["parameters"] if p["key"] == "smile.midline.angulation")
    assert p.get("confidence") is not None and undetermined[0]["uncertainty"] == []    # no spread of no value
    assert undetermined[0]["_nulls"]["value"]["codes"] == [
        "status=undetermined", f"undetermined_reason={p['undetermined_reason']}"]
    tooth = next(x for x in found if x["entity"]["kind"] == "tooth")          # a value of one tooth names it
    assert tooth["entity"]["namespace"] == "dental-photo" and tooth["quantity"] == "parameter:smile.gingival_display"


def test_dental_tmj_mri_joints_keep_their_side_unconfirmed_and_their_research_state():
    found = made("dental-tmj-mri", "tmj_findings")
    f = one(found, "disc_closed:category", side="R")
    assert f["value"] == "displaced" and f["entity"]["side_confirmed"] is False
    assert "validation_status=research" in f["source_status"]
    # the joint's own review, the provisional parameters of the module's rules, its key slices (R5-08)
    doc = raw("dental-tmj-mri", "tmj_findings")
    j = next(x for x in doc["joints"] if x["side"] == "R")
    assert f"joint.needs_review={str(j['needs_review']).lower()}" in f["source_status"]
    assert {f"rules_provisional={x}" for x in doc["rules_provisional_params"]} <= set(f["source_status"])
    e = j["disc_closed"]["evidence"][0]
    assert {f"key_slice={e['slice_role']}:{e['slice_index']}", f"image={e['image_ref']}"} <= set(f["evidence"])
    left = one(found, "osseous:djd_category", side="L")              # an aspect's own reasons, with its value
    assert "reason=mri_screening_only" in left["source_status"]


def test_a_value_that_could_be_a_date_or_a_card_is_not_taken():
    doc = raw("dental-tmj-mri", "tmj_findings")
    doc["joints"][0]["disc_closed"]["category"] = "2026-11-30"
    f = one(made("dental-tmj-mri", "tmj_findings", doc), "disc_closed:category", side="R")
    assert f["value"] is None and "value_not_taken" in f["_nulls"]["value"]["codes"]
    doc = raw("dental-photo", "photo_analysis")
    doc["parameters"][0]["value"] = float("nan")
    assert made("dental-photo", "photo_analysis", doc)[0]["value"] is None
    # a category is lower-case letters, digits and `_` that the screen of notes passes: no date in words, no name
    # written as a name, no number that could be a card (the review of phase 5, R5-15)
    p = next(x for x in doc["parameters"] if x["key"] == "smile.lip_line")
    for bad in ("seen_30_nov_2026_by_petrenko", "Petrenko", "4111111111111111", "high line", "x" * 42):
        p["value"] = bad
        f = one(made("dental-photo", "photo_analysis", doc), "parameter:smile.lip_line")
        assert f["value"] is None and "value_not_taken" in f["_nulls"]["value"]["codes"], bad
    p["value"] = "high"
    assert one(made("dental-photo", "photo_analysis", doc), "parameter:smile.lip_line")["value"] == "high"
    # a module's words (a norm's source) as screened lines: a date in them withholds the line
    doc = raw("dental-ceph", "ceph_analysis")
    doc["measurements"]["SNA"]["norm"]["source"] = "checked 30.11.2026"
    assert one(made("dental-ceph", "ceph_analysis", doc), "measurement:SNA")["verdicts"][0]["text"] == ["redacted"]


# ------------------------------------------------------------------------------------------- in the case document
def test_the_case_carries_the_findings_of_its_accepted_results(full_case):
    doc = full_case
    by_id = {r["result_id"]: r for r in doc["module_results"]}
    assert doc["findings"] and case.problems(doc) == []
    assert [f["finding_id"] for f in doc["findings"]] == [f"f{n + 1}" for n in range(len(doc["findings"]))]
    assert {by_id[f["result_id"]]["kind"] for f in doc["findings"]} == {k for _, k in FIXTURES} & {
        r["kind"] for r in doc["module_results"] if r["accepted"]}
    for n, f in enumerate(doc["findings"]):
        assert (f["value"] is None) == (f"/findings/{n}/value" in doc["null_reasons"])


@pytest.mark.parametrize("change,problem", [
    (lambda d, f: f.update(frame="photo"), "not in its module's frame"),
    (lambda d, f: f.update(quantity="tooth:invented"), "a quantity its module's contract does not name"),
    (lambda d, f: f.update(finding_id="f99999"), "not numbered in order"),
    (lambda d, f: f.update(result_id="dental-ct:99"), "of no accepted result"),
    (lambda d, f: f["entity"].update(namespace="dental-seg"), "a tooth outside its module's namespace"),
    (lambda d, f: next(r for r in d["module_results"] if r["result_id"] == f["result_id"]).update(accepted=False),
     "of no accepted result"),
    (lambda d, f: f.update(quantity="tooth:angulation_deg:more"), "a quantity its module's contract does not name"),
])
def test_the_parser_refuses_a_finding_the_builder_does_not_make(full_case, change, problem):
    doc = copy.deepcopy(full_case)
    f = next(x for x in doc["findings"] if x["entity"]["kind"] == "tooth" and x["result_id"].startswith("dental-ct"))
    change(doc, f)
    assert any(problem in p for p in case.problems(doc)), problem


@pytest.mark.parametrize("quantity,value", [("rule:sagittal_class", "Petrenko"), ("rule:sagittal_class", "class_ii"),
                                            ("eruption:verdict:winter", "seen 30 nov"),
                                            ("edentulous:state", "seen_30_nov_2026"),
                                            # a category or a truth value where dental-ct writes a number (Д-206,
                                            # RC5D-05)
                                            ("parallelism:md_angle_difference_deg", "wide"),
                                            ("tooth:angulation_deg", True),
                                            ("transverse:intermolar_crown_width_mm", "wide")])
def test_the_parser_refuses_a_value_its_modules_contract_does_not_take(full_case, quantity, value):
    """Д-166 (the re-check of phase 5, RC5-04): a stored document holding, for a quantity whose values the contract
    lists, a value it does not list - or, for another, a text that is no category the screen of notes passes - is
    refused, as its builder never makes one (the case's schema alone bounds the text, not its sense)."""
    doc = copy.deepcopy(full_case)
    f = next(x for x in doc["findings"] if x["quantity"] == quantity)
    f["value"] = value
    assert any("a value its module's contract does not take" in p for p in case.problems(doc)), (quantity, value)


# ------------------------------------------------------------------------------------- lens 2: aligners (Д-178)
def test_dental_segs_crown_surfaces_objects_and_contacts_are_said_per_tooth_as_it_gives_them():
    """Lens 2, A-1 and A-2: per tooth, whether dental-seg gives its crown mesh (by its sha256), its closed crown, its
    surfaces, its frame and crown axis - a part it does not give with its own null reason -, its gingival margin
    (closed or not), its restoration and eruption as it names them, each object it says is on the tooth by its type
    (and no other), and its contacts: an empty list with no reason is no value (it says no absence: ЗК-24)."""
    doc = raw("dental-seg", "scan_segmentation")
    found = made("dental-seg", "scan_segmentation", doc)
    t41 = next(t for t in doc["teeth"] if t["fdi"] == 41)
    mesh = one(found, "tooth:crown_mesh", fdi=41)
    assert mesh["value"] is True and mesh["evidence"] == [f"crown_mesh={t41['crown_mesh']['sha256']}"]
    for name in ("closed_crown", "surfaces", "frame", "long_axis_crown"):
        f = one(found, f"tooth:{name}", fdi=41)
        assert f["value"] is None and f["_nulls"]["value"] == {"reason": "not_provided_by_module",
                                                               "codes": [f"{name}={t41['null_reasons'][name]}"]}, name
    gm = one(found, "tooth:gingival_margin", fdi=41)
    assert gm["value"] is True and gm["source_status"] == ["closed=false"]
    assert one(found, "tooth:restoration", fdi=41)["value"] == t41["restoration"]
    assert one(found, "tooth:eruption", fdi=41)["value"] == t41["eruption"]
    # the attachment on 41 (its instance 1), on no other tooth; its type as the module writes it
    objects = [f for f in found if f["quantity"] == "tooth:object"]
    assert [(f["entity"]["fdi"], f["value"]) for f in objects] == [(41, "attachment")]
    contacts = one(found, "tooth:contacts", fdi=41)
    assert t41["contacts"] == [] and contacts["value"] is None
    assert contacts["_nulls"]["value"] == {"reason": "not_provided_by_module", "codes": ["contacts=empty_list"]}
    assert objects[0]["source_status"] == ["object_id=1", "subtype=null", "relation=attached", "relation=covered"]
    # contacts it gives: said with their count, each the gap to its neighbour by the pair's numbers as it measures
    # it; a neighbour it does not hold said so; a type it does not name: the platform's refusal
    # (a metric of its schema; no definition of a contact's gap is named by the module: its builder's placeholder)
    gap = {"value": 0.4, "unit": "mm", "status": "measured", "definition": "MP-TBD", "landmarks": [], "ci95": [0.3, 0.5],
           "null_reasons": {}}
    t41["contacts"] = [{"neighbour_instance_id": 2, "points": [], "gap_mm": gap},
                       {"neighbour_instance_id": 9, "points": [], "gap_mm": gap}]
    doc["objects"][0]["type"] = "magnet"
    found = made("dental-seg", "scan_segmentation", doc)
    contacts = one(found, "tooth:contacts", fdi=41)
    assert contacts["value"] is True and contacts["source_status"] == ["contacts=2"]
    pair = one(found, "contact:gap_mm", kind="tooth_pair")
    assert pair["entity"] == {"kind": "tooth_pair", "fdi": 41, "fdi2": 31, "namespace": "dental-seg"}
    assert (pair["value"], pair["unit"], pair["uncertainty"]) == (0.4, "mm", [{"kind": "ci95", "low": 0.3, "high": 0.5}])
    lost = one(found, "contact:gap_mm", kind="tooth")
    # a gap it measured to a neighbour the file does not hold: no pair of numbers holds it - the platform's refusal,
    # the neighbour said absent (RC5B-04)
    assert lost["value"] is None and lost["_nulls"]["value"] == {
        "reason": "value_not_taken", "codes": ["neighbour_instance_id=9", "neighbour=absent", "value_not_taken"]}
    obj = one(found, "tooth:object", fdi=41)
    assert obj["value"] is None and obj["_nulls"]["value"]["reason"] == "value_not_taken"
    assert FD.problems("dental-seg", "scan_segmentation", found) == []
    # a flag the module puts on the object goes with it, its words never (RC5A-06)
    doc["objects"][0]["type"] = "attachment"
    doc["quality"]["flags"].append({"code": "object_on_tooth", "target": {"object": 1}, "severity": "review",
                                    "reason": "object 1 on tooth 41"})
    obj = one(made("dental-seg", "scan_segmentation", doc), "tooth:object", fdi=41)
    assert obj["source_status"][-1:] == ["flag.review=object_on_tooth"] and obj["value"] == "attachment"
    # a gap it does not measure: no value, with its own status; an object only covering the tooth, or only attached
    # to it, said by that relation alone; one the tooth names that the file does not hold said as absent
    t41["contacts"] = [{"neighbour_instance_id": 2, "points": [],
                        "gap_mm": {**gap, "value": None, "status": None, "ci95": None,
                                   "null_reasons": {"value": "requires_landmarks"}}}]
    doc["objects"][0]["type"] = "attachment"
    doc["objects"][0]["attached_to_teeth"] = []
    t41["covered_by_objects"] = [1, 7]
    found = made("dental-seg", "scan_segmentation", doc)
    pair = one(found, "contact:gap_mm", kind="tooth_pair")
    assert pair["value"] is None and pair["_nulls"]["value"]["codes"] == ["value=requires_landmarks", "status=null"]
    got = [(f["value"], f["source_status"], f["_nulls"].get("value", {}).get("codes"))
           for f in found if f["quantity"] == "tooth:object"]
    assert got == [("attachment", ["object_id=1", "subtype=null", "relation=covered", "flag.review=object_on_tooth"], None),
                   (None, [], ["covered_by_objects=7", "object=absent"])]
    doc["objects"][0]["attached_to_teeth"] = [1]
    t41["covered_by_objects"] = []
    found = made("dental-seg", "scan_segmentation", doc)
    assert one(found, "tooth:object", fdi=41)["source_status"] == ["object_id=1", "subtype=null", "relation=attached",
                                                                   "flag.review=object_on_tooth"]
    assert FD.problems("dental-seg", "scan_segmentation", found) == []


def test_dental_segs_listed_values_are_its_own_schemas():
    """The values the contract lists for dental-seg's categories are its 2.0 schema's (the copy the platform holds and
    validates with, which the repository's test holds to the module's own): a restoration, an eruption, an object's
    type - the review of lens 2 (R5A-14) found them equal by hand, held by nothing."""
    s = json.loads((Path(FD.__file__).parent / "module_schemas" / "dental-seg" / "dental-seg-2.0.schema.json")
                   .read_text(encoding="utf-8"))

    def enum(node: dict) -> list:
        return node.get("enum") or [v for x in node.get("anyOf", []) for v in x.get("enum", [])]
    tooth = s["$defs"]["tooth"]["properties"]
    for quantity, node in (("tooth:restoration", tooth["restoration"]), ("tooth:eruption", tooth["eruption"]),
                           ("tooth:object", s["$defs"]["object"]["properties"]["type"]),
                           ("object", s["$defs"]["object"]["properties"]["type"])):
        assert list(FD.listed("dental-seg", "scan_segmentation", quantity)) == enum(node), quantity


def test_an_object_dental_seg_relates_to_no_numbered_tooth_is_said_and_a_tooths_flags_go_with_it():
    """R5A-04, R5A-13 (Д-178): an object the module relates to no numbered tooth - its relations empty, as its code of
    this version writes every object (which says no absence: ЗК-26), or only to a tooth it gives no number - is said by
    its type, never left out; the flags its quality table puts on a tooth (and the tooth's own list) go with every
    finding of that tooth, its words never."""
    doc = raw("dental-seg", "scan_segmentation")
    t41, t31 = (next(t for t in doc["teeth"] if t["fdi"] == n) for n in (41, 31))
    doc["objects"][0]["attached_to_teeth"] = []
    t41["covered_by_objects"] = []
    found = made("dental-seg", "scan_segmentation", doc)
    assert not [f for f in found if f["quantity"] == "tooth:object"]
    obj = one(found, "object", kind="arch")
    assert (obj["entity"], obj["value"]) == ({"kind": "arch", "jaw": "lower"}, "attachment")
    assert obj["source_status"] == ["object_id=1", "subtype=null", "relation=empty_list"]
    # 31's flag in the quality table: with each of its findings, without its words; none on 41
    flag = "flag.review=low_tooth_confidence"
    assert doc["quality"]["flags"][0]["target"] == {"tooth": t31["instance_id"]}
    of31 = [f for f in found if f["entity"].get("fdi") == 31]
    assert of31 and all(flag in f["source_status"] for f in of31)
    assert not [f for f in found if f["entity"].get("fdi") == 41 and flag in f["source_status"]]
    assert not [c for f in found for c in f["source_status"] if "below" in c or "threshold" in c]
    # a tooth it gives no number, the object attached to it and a flag of its own list: said at the arch - its crown
    # too, each part with its nearest number, its code and its flags (R5A-04); the object with its own flag
    t31.update(fdi=None, nearest_fdi=31, supernumerary=True, flags=["crown_spill"])
    t31["null_reasons"].pop("nearest_fdi", None)
    doc["objects"][0]["attached_to_teeth"] = [t31["instance_id"]]
    doc["quality"]["flags"].append({"code": "low_object_confidence", "target": {"object": 1}, "severity": "review",
                                    "reason": "object 1 below the review threshold"})
    found = made("dental-seg", "scan_segmentation", doc)
    obj = one(found, "object", kind="arch")
    assert obj["source_status"] == ["object_id=1", "subtype=null", "attached_to=nearest:31",
                                    "flag.review=low_object_confidence"]
    unnumbered = one(found, "tooth:unnumbered", kind="arch")
    assert unnumbered["source_status"][-2:] == [flag, "flag=crown_spill"]
    crown = [f for f in found if f["entity"] == {"kind": "arch", "jaw": "lower"} and f["quantity"].startswith("tooth:")
             and f["quantity"] != "tooth:unnumbered"]
    assert {f["quantity"] for f in crown} >= {"tooth:crown_mesh", "tooth:surfaces", "tooth:gingival_margin",
                                             "tooth:restoration", "tooth:eruption", "tooth:contacts"}
    assert all(f["source_status"][:2] == ["nearest_fdi=31", f"code={t31['code']}"] and flag in f["source_status"]
               and "flag=crown_spill" in f["source_status"] for f in crown)
    assert one(found, "tooth:crown_mesh", kind="arch")["evidence"] == [f"crown_mesh={t31['crown_mesh']['sha256']}"]
    assert not [f for f in found if f["quantity"] == "tooth:object"]       # its object said once, at its arch
    # its contact: no pair of numbers holds the gap it measured - refused, said so
    t31["contacts"] = [{"neighbour_instance_id": t41["instance_id"], "points": [],
                        "gap_mm": {"value": 0.4, "unit": "mm", "status": "measured", "definition": "MP-TBD",
                                   "landmarks": [], "ci95": None, "null_reasons": {}}}]
    gap = one(made("dental-seg", "scan_segmentation", doc), "contact:gap_mm", kind="arch")
    assert gap["_nulls"]["value"]["reason"] == "value_not_taken" and "tooth=not_numbered" in gap["_nulls"]["value"]["codes"]
    # an object attached to a tooth the file does not hold: said absent, never `empty_list`
    doc["objects"][0]["attached_to_teeth"] = [9]
    obj = one(made("dental-seg", "scan_segmentation", doc), "object", kind="arch")
    assert obj["source_status"] == ["object_id=1", "subtype=null", "attached_to=absent:9",
                                    "flag.review=low_object_confidence"]
    # every relation it writes is said (RC5B-04): attached to 41 and to an instance the file does not hold - with 41,
    # the other relation beside it; attached to the tooth without a number and covering 41 - with 41, the attachment
    # beside it; a tooth without a number naming an object the file does not hold - said at its arch
    doc["objects"][0]["attached_to_teeth"] = [t41["instance_id"], 9]
    found = made("dental-seg", "scan_segmentation", doc)
    assert one(found, "tooth:object", fdi=41)["source_status"] == [
        "object_id=1", "subtype=null", "relation=attached", "attached_to=absent:9", "flag.review=low_object_confidence"]
    doc["objects"][0]["attached_to_teeth"] = [t31["instance_id"]]
    t41["covered_by_objects"] = [1]
    found = made("dental-seg", "scan_segmentation", doc)
    assert one(found, "tooth:object", fdi=41)["source_status"] == [
        "object_id=1", "subtype=null", "relation=covered", "attached_to=nearest:31", "flag.review=low_object_confidence"]
    assert not [f for f in found if f["quantity"] == "object"]
    # an object only covering the tooth without a number: at its arch, by that relation
    doc["objects"][0]["attached_to_teeth"] = []
    t41["covered_by_objects"] = []
    t31["covered_by_objects"] = [1]
    obj = one(made("dental-seg", "scan_segmentation", doc), "object", kind="arch")
    assert obj["source_status"] == ["object_id=1", "subtype=null", "covers=nearest:31", "flag.review=low_object_confidence"]
    t31["covered_by_objects"] = [7]
    gone = [f for f in made("dental-seg", "scan_segmentation", doc) if f["quantity"] == "tooth:object"
            and f["entity"]["kind"] == "arch"]
    assert [(f["value"], f["source_status"][:2], f["_nulls"]["value"]["codes"]) for f in gone] == [
        (None, ["nearest_fdi=31", f"code={t31['code']}"], ["covered_by_objects=7", "object=absent"])]
    assert FD.problems("dental-seg", "scan_segmentation", found) == []


def test_dental_cts_marks_on_a_verdict_a_planner_tooth_and_its_envelope_go_with_their_values():
    """R5A-06, R5A-07, R5A-08: a verdict's own limit (an enabled papilla risk read where no CEJ was found; an enabled
    status of 38 on dental-ct's analysis whose lower jaw borrows the upper's plane, limited as its pipeline limits a
    borrowing jaw's eruption entry - RC7C-01: it writes no class there, Д-261) is said with its result; a planner tooth's marks on the tooth as a whole - its root
    boundary estimated (R-FUS-02), a number that contradicts its place (P1-12), its registration's limit - go with every
    value of it, and its root says where its boundary was taken; an envelope level that holds a number is given beside
    the null levels the file's one list of reasons speaks for."""
    doc = raw("dental-ct", "cbct_analysis")
    entry = next(e for e in doc["pairs"]["interdental"] if e["pair"] == [17, 16])
    entry["verdicts"]["papilla_risk"]["status"] = "enabled"
    entry["papilla_risk"] = "moderate"
    entry.setdefault("limited", {})["papilla_risk"] = ["cej_not_found"]
    found = made("dental-ct", "cbct_analysis", doc)
    risk = one(found, "interdental:verdict:papilla_risk", fdi=17, fdi2=16)
    assert risk["value"] == "moderate" and "limited.papilla_risk=cej_not_found" in risk["source_status"]
    # the status enabled as with its parameter approved (planted), with the result and the limit its pipeline would then
    # write (its `limit_borrowed`: an eruption entry's values of a borrowing jaw's tooth that are not none)
    bor = ct_fixture("borrowed")
    e38 = bor["structures"]["eruption"]["38"]
    e38["verdicts"]["status"] = {"status": "enabled", "params": ["impacted_depth_mm"]}        # its Params.verdict
    e38["status"] = "below the occlusal plane (unerupted, impacted or infra-occluded)"
    e38["limited"]["status"] = ["dependency:frame_lower", "param_pending:min_teeth_plane"]
    status = one(made("dental-ct", "cbct_analysis", bor), "eruption:verdict:status", fdi=38)
    assert status["value"] is True and "limited.status=dependency:frame_lower" in status["source_status"]
    plan = json.loads((MODULE_FIXTURES / FIXTURES[("dental-ct", "cbct_planner_scan_frame")]).read_text(encoding="utf-8"))
    t16 = plan["teeth"]["16"]
    assert t16["limited"]["root_boundary"] == ["cej_not_found"] and t16["files"]["root_boundary"] == "estimated"
    t16["limited"]["numbering"] = ["fdi_position_mismatch"]
    t11 = plan["teeth"]["11"]
    t11["envelope_mm"]["buccal"].update(cervical=1.2, middle=0.8)
    t11["not_assessed"]["envelope_mm"] = ["dependency:bone_thickness"]
    found = FD.extract("dental-ct", "cbct_planner_scan_frame", plan)
    of16 = [f for f in found if f["entity"].get("fdi") == 16]
    wide = {"limited.registration=handedness_undetermined", "limited.root_boundary=cej_not_found",
            "limited.numbering=fdi_position_mismatch"}
    assert of16 and all(wide <= set(f["source_status"]) for f in of16)
    root = one(found, "tooth:root", fdi=16)
    assert "root_boundary=estimated" in root["source_status"]
    assert not [c for f in of16 for c in f["source_status"] if c.startswith(("limited.cej=", "limited.center_of"))
                and f["quantity"] not in ("tooth:cej", "tooth:center_of_resistance")]
    # a tooth the file names only as not assessed: its fusion's own reasons are no numbering, any other is the reason
    # its analysis withholds the number - said as such (RC5A-01)
    plan["not_assessed"]["teeth.48"] = ["no_class:primary_tooth"]
    found = FD.extract("dental-ct", "cbct_planner_scan_frame", plan)
    assert one(found, "tooth", fdi=48)["source_status"] == ["not_assessed.numbering=no_class:primary_tooth"]
    assert one(found, "tooth", fdi=38)["source_status"] == []           # dependency:scan_crown: the fusion's own
    env = {(f["quantity"]): f for f in found if f["entity"].get("fdi") == 11 and f["quantity"].startswith("envelope:")}
    assert (env["envelope:buccal:cervical"]["value"], env["envelope:buccal:middle"]["value"]) == (1.2, 0.8)
    assert env["envelope:buccal:apical"]["value"] is None and env["envelope:buccal:apical"]["_nulls"]["value"][
        "codes"] == ["envelope_mm=dependency:bone_thickness"]
    assert FD.problems("dental-ct", "cbct_planner_scan_frame", found) == []


def test_dental_cts_interdental_table_is_read_pair_by_pair_with_each_entrys_own_marks():
    """Lens 2, A-2: per pair of neighbouring teeth (a finding of the pair, in dental-ct's numbering): the gap between
    the crowns where dental-ct sees one, the contact's height above the crest - each with the entry's own
    `not_assessed` and `limited` -, its verdict `papilla_risk` as it stands (a result only while enabled); an entry
    that names no two teeth (a number missing, or one tooth twice) is no pair, said as such, never left out; a table it
    does not give is one finding with its reasons."""
    doc = raw("dental-ct", "cbct_analysis")
    found = made("dental-ct", "cbct_analysis", doc)
    entries = doc["pairs"]["interdental"]
    pairs = sorted({(f["entity"]["fdi"], f["entity"]["fdi2"]) for f in found if f["entity"]["kind"] == "tooth_pair"
                    and f["quantity"].startswith("interdental:")})
    assert pairs == sorted(tuple(e["pair"]) for e in entries)
    assert all(f["entity"]["namespace"] == "dental-ct" for f in found if f["entity"]["kind"] == "tooth_pair")
    touching = next(e for e in entries if e["pair"] == [17, 16])
    gap = one(found, "interdental:contact_gap_mm", fdi=17, fdi2=16)
    assert gap["value"] is None and gap["_nulls"]["value"]["codes"] == [
        f"contact_gap_mm={r}" for r in touching["not_assessed"]["contact_gap_mm"]]
    crest = one(found, "interdental:contact_to_crest_mm", fdi=17, fdi2=16)
    assert (crest["value"], crest["unit"]) == (touching["contact_to_crest_mm"], "mm")
    assert crest["source_status"] == [f"limited.contact_to_crest_mm={r}" for r in touching["limited"]["contact_to_crest_mm"]]
    spaced = next(e for e in entries if e.get("contact_gap_mm") is not None)
    a, b = spaced["pair"]
    assert one(found, "interdental:contact_gap_mm", fdi=a, fdi2=b)["value"] == spaced["contact_gap_mm"]
    no_contact = one(found, "interdental:contact_to_crest_mm", fdi=a, fdi2=b)
    assert no_contact["value"] is None and "contact_to_crest_mm=no_contact" in no_contact["_nulls"]["value"]["codes"]
    risk = one(found, "interdental:verdict:papilla_risk", fdi=17, fdi2=16)
    assert risk["value"] is None and risk["verdicts"][0]["state"] == "disabled"
    # enabled: its result as dental-ct writes it (a category); an entry that names no two teeth: no pair, said
    touching["verdicts"]["papilla_risk"]["status"] = "enabled"
    touching["papilla_risk"] = "moderate"
    entries += [{"pair": [17, "x"], "contact_gap_mm": 1.0}, {"pair": [16, 16], "contact_gap_mm": 1.0}]
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "interdental:verdict:papilla_risk", fdi=17, fdi2=16)["value"] == "moderate"
    assert len([f for f in found if f["entity"]["kind"] == "tooth_pair" and f["quantity"].startswith("interdental:")]) \
        == 3 * len(pairs)
    nameless = [f for f in found if f["quantity"] == "interdental"]
    assert [(f["entity"], f["value"], f["_nulls"]["value"]["codes"]) for f in nameless] == 2 * [
        ({"kind": "structure", "name": "interdental"}, None, ["interdental.pair=not_two_tooth_numbers"])]
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    # a jaw of the analysis's teeth with no entry in the table: said (ЗК-27), the other jaw's pairs as they are
    doc["pairs"]["interdental"] = [e for e in entries if isinstance(e.get("pair"), list) and e["pair"][0] // 10 in (1, 2)]
    found = made("dental-ct", "cbct_analysis", doc)
    lower = one(found, "interdental", kind="jaw")
    assert (lower["entity"], lower["_nulls"]["value"]["codes"]) == ({"kind": "jaw", "jaw": "lower"},
                                                                    ["interdental.lower=no_entry"])
    assert [f for f in found if f["entity"]["kind"] == "tooth_pair" and f["quantity"].startswith("interdental:")]
    doc["pairs"] = {}
    doc.setdefault("not_assessed", {})["pairs"] = ["orientation_unconfirmed"]
    absent = one(made("dental-ct", "cbct_analysis", doc), "interdental", name="interdental")
    assert absent["value"] is None and absent["_nulls"]["value"]["codes"] == ["pairs=orientation_unconfirmed"]


def test_dental_cts_root_tables_and_mini_screw_sites_are_read_pair_by_pair_with_each_entrys_own_marks():
    """Lens 3, B-2 and B-3: dental-ct's parallelism, root proximity and mini-screw sites per pair of neighbouring teeth
    (a finding of the pair, in its numbering) - each value with the entry's own marks: its `not_assessed` and
    `limited` for the value, its level or the whole table, the entry's `suspicion` (a distance below the resolution,
    never a measured contact) with a value it does not give below its resolution and its verdicts only (R5C-06,
    RC5C-05) -, the levels of a site in
    their order, each named by its table and level, the module's sense of a signed or relative value (R5C-13), its
    verdict as it stands (a result only while enabled, one of the values its code writes); its points never read."""
    doc = raw("dental-ct", "cbct_analysis")
    found = made("dental-ct", "cbct_analysis", doc)
    par, prox, sites = doc["pairs"]["parallelism"], doc["pairs"]["root_proximity"], doc["structures"]["tad_sites"]
    for name, table in (("parallelism", par), ("root_proximity", prox), ("tad_sites", sites)):
        got = sorted({(f["entity"]["fdi"], f["entity"]["fdi2"]) for f in found if f["entity"]["kind"] == "tooth_pair"
                      and f["quantity"].startswith(name + ":")})
        assert got == sorted(tuple(e["pair"]) for e in table), name
    first = one(found, "parallelism:md_angle_difference_deg", fdi=17, fdi2=16)
    assert (first["value"], first["unit"], first["source_status"]) == (
        par[0]["md_angle_difference_deg"], "deg", ["sign=positive_when_the_roots_diverge_apically"])
    # a distance below the resolution: no value, its reasons, the pair's suspicion with it and with the verdict
    close = next(e for e in prox if e.get("suspicion"))
    a, b = close["pair"]
    d = one(found, "root_proximity:min_root_distance_mm", fdi=a, fdi2=b)
    assert d["value"] is None and d["_nulls"]["value"]["codes"] == [
        f"min_root_distance_mm={r}" for r in close["not_assessed"]["min_root_distance_mm"]]
    assert d["source_status"] == ["suspicion=possible_contact"]
    assert "suspicion=possible_contact" in one(found, "root_proximity:verdict:proximity", fdi=a, fdi2=b)["source_status"]
    height = one(found, "root_proximity:at_height_above_apex_mm", fdi=a, fdi2=b)
    assert (height["value"], height["unit"]) == (close["at_height_above_apex_mm"], "mm")
    assert height["source_status"] == ["height_from=the_apices_mean_along_the_pairs_axis"]   # measured: no suspicion
    measured = one(found, "root_proximity:min_root_distance_mm", fdi=17, fdi2=16)
    assert measured["value"] == prox[0]["min_root_distance_mm"] and measured["source_status"] == []
    verdict = one(found, "root_proximity:verdict:proximity", fdi=17, fdi2=16)
    assert verdict["value"] is None and verdict["verdicts"][0]["state"] == "disabled"
    # a site: its levels in their order, each named by its table and level; the whole table's limit with each
    site = sites[0]
    levels = [f for f in found if f["quantity"].startswith("tad_sites:inter_radicular_mm:")
              and (f["entity"]["fdi"], f["entity"]["fdi2"]) == tuple(site["pair"])]
    assert [f["quantity"].rsplit(":", 1)[1] for f in levels] == sorted(site["inter_radicular_mm"], key=float)
    assert [f["value"] for f in levels] == [site["inter_radicular_mm"][k] for k in sorted(site["inter_radicular_mm"], key=float)]
    assert all(f["source_status"] == [f"limited.inter_radicular_mm={r}" for r in site["limited"]["inter_radicular_mm"]]
               for f in levels)
    # a site with a level below the resolution: that level without a value, its reasons and the site's suspicion; a
    # level it measured without the suspicion (R5C-06)
    thin = next(e for e in sites if e.get("suspicion") and any(FD._number(x) is not None for x in e["inter_radicular_mm"].values()))
    a, b = thin["pair"]
    low = next(k for k in thin["inter_radicular_mm"]
               if "below_resolution" in thin.get("not_assessed", {}).get(f"inter_radicular_mm.{k}", []))
    shut = one(found, f"tad_sites:inter_radicular_mm:{low}", fdi=a, fdi2=b)
    assert shut["value"] is None and shut["_nulls"]["value"]["codes"] == [
        f"inter_radicular_mm.{low}={r}" for r in thin["not_assessed"][f"inter_radicular_mm.{low}"]]
    assert "suspicion=possible_contact" in shut["source_status"]
    wide = next(k for k, x in thin["inter_radicular_mm"].items() if FD._number(x) is not None)
    assert "suspicion=possible_contact" not in one(found, f"tad_sites:inter_radicular_mm:{wide}", fdi=a, fdi2=b)["source_status"]
    # a level the site leaves out for another reason (too little root at it) says its own reason alone: the suspicion
    # comes from a distance below the resolution, never from it (RC5C-05)
    e, k = next((e, k) for e in sites if e.get("suspicion") for k in e["inter_radicular_mm"]
                if "below_resolution" not in (e.get("not_assessed") or {}).get(f"inter_radicular_mm.{k}", ["below_resolution"]))
    other = one(found, f"tad_sites:inter_radicular_mm:{k}", fdi=e["pair"][0], fdi2=e["pair"][1])
    assert other["value"] is None and "suspicion=possible_contact" not in other["source_status"]
    assert other["_nulls"]["value"]["codes"] == [
        f"inter_radicular_mm.{k}={r}" for r in e["not_assessed"][f"inter_radicular_mm.{k}"]]
    # no point of an entry read: a planner's input, never a value of a lens
    assert not [c for f in found for c in f["source_status"] + f["evidence"] if "point" in c]
    # enabled: the result as dental-ct's code writes it, words with a space included; one it never writes refused
    site["verdicts"]["suitability"]["status"] = "enabled"
    site["suitability"] = "not suitable"
    close["verdicts"]["proximity"]["status"] = "enabled"
    close["proximity"] = "critical"
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "tad_sites:verdict:suitability", fdi=17, fdi2=16)["value"] == "not suitable"
    assert one(found, "root_proximity:verdict:proximity", fdi=close["pair"][0], fdi2=close["pair"][1])["value"] == "critical"
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    site["suitability"] = "maybe later"
    refused = one(made("dental-ct", "cbct_analysis", doc), "tad_sites:verdict:suitability", fdi=17, fdi2=16)
    assert refused["value"] is None


def test_a_level_or_value_dental_ct_marks_as_not_assessed_is_none_whatever_its_file_holds_there():
    """R5C-02, R5C-04: a site's level that holds a number under its own mark, under the whole table's mark, or under a
    mark of the file above the table (`not_assessed["structures.tad_sites"]`, `["pairs"]`), and an envelope level that
    holds a number beside its own mark: no value - the module's reasons said, never the number."""
    doc = raw("dental-ct", "cbct_analysis")
    site = next(e for e in doc["structures"]["tad_sites"] if all(FD._number(x) is not None for x in e["inter_radicular_mm"].values()))
    a, b = site["pair"]
    first, second = sorted(site["inter_radicular_mm"], key=float)[:2]
    site.setdefault("not_assessed", {})[f"inter_radicular_mm.{first}"] = ["below_resolution"]
    found = made("dental-ct", "cbct_analysis", doc)
    marked = one(found, f"tad_sites:inter_radicular_mm:{first}", fdi=a, fdi2=b)
    assert marked["value"] is None and marked["_nulls"]["value"]["codes"] == [f"inter_radicular_mm.{first}=below_resolution"]
    assert one(found, f"tad_sites:inter_radicular_mm:{second}", fdi=a, fdi2=b)["value"] == site["inter_radicular_mm"][second]
    site["not_assessed"] = {"inter_radicular_mm": ["dependency:contact_to_crest_mm"]}
    found = made("dental-ct", "cbct_analysis", doc)
    assert all(f["value"] is None and "inter_radicular_mm=dependency:contact_to_crest_mm" in f["_nulls"]["value"]["codes"]
               for f in found if f["quantity"].startswith("tad_sites:inter_radicular_mm:")
               and (f["entity"]["fdi"], f["entity"]["fdi2"]) == (a, b))
    del site["not_assessed"]
    doc.setdefault("not_assessed", {}).update({"structures.tad_sites": ["orientation_unconfirmed"],
                                               "pairs": ["orientation_unconfirmed"]})
    found = made("dental-ct", "cbct_analysis", doc)
    for prefix in ("tad_sites:", "root_proximity:", "parallelism:", "interdental:"):
        mine = [f for f in found if f["quantity"].startswith(prefix) and f["entity"]["kind"] == "tooth_pair"]
        assert mine and all(f["value"] is None for f in mine), prefix
    assert all("tad_sites=orientation_unconfirmed" in f["_nulls"]["value"]["codes"]
               for f in found if f["quantity"].startswith("tad_sites:"))
    # an envelope level that holds a number beside its own mark: none, its reason said
    doc = raw("dental-ct", "cbct_analysis")
    key = next(k for k, t in doc["teeth"].items() if isinstance(t, dict) and isinstance(t.get("bone"), dict))
    env = doc["teeth"][key]["bone"]["envelope"]
    env["buccal"]["middle"] = 2.0                         # its mark `param_pending:envelope_margin_mm` kept
    cell = one(made("dental-ct", "cbct_analysis", doc), "bone_envelope:buccal:middle", fdi=int(key))
    assert cell["value"] is None and cell["_nulls"]["value"]["codes"] == [
        f"envelope.buccal.middle={r}" for r in env["buccal"]["not_assessed"]["middle"]]


def test_a_malformed_value_of_a_pair_table_is_one_finding_never_the_whole_file_refused():
    """R5C-05: a value no number where one belongs, or a site's table of levels that is none, is one finding the
    platform did not take (or the module's null) - the file and its other findings kept (Д-173)."""
    doc = raw("dental-ct", "cbct_analysis")
    spaced = next(e for e in doc["pairs"]["interdental"] if FD._number(e.get("contact_gap_mm")) is not None)
    spaced["contact_gap_mm"] = {"value": 0.4}               # a gap the module measured, written as no number
    doc["structures"]["tad_sites"][0]["inter_radicular_mm"] = None
    doc["structures"]["tad_sites"][1]["inter_radicular_mm"] = 4.2
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    a, b = spaced["pair"]
    gap = one(found, "interdental:contact_gap_mm", fdi=a, fdi2=b)
    assert gap["value"] is None and gap["_nulls"]["value"]["reason"] == "value_not_taken"
    # RC5C-04: a category or a truth value where a number belongs is no measurement either, in a table per pair, in
    # a level and in any value of the file with a unit
    words = raw("dental-ct", "cbct_analysis")
    words["pairs"]["parallelism"][0]["md_angle_difference_deg"] = "wide"
    words["pairs"]["parallelism"][1]["md_angle_difference_deg"] = True
    site = next(e for e in words["structures"]["tad_sites"] if FD._number(e["inter_radicular_mm"].get("4")) is not None)
    site["inter_radicular_mm"]["4"] = "wide"
    words["structures"]["transverse"]["upper"]["intermolar_crown_width_mm"] = True
    got = made("dental-ct", "cbct_analysis", words)
    assert FD.problems("dental-ct", "cbct_analysis", got) == []
    for f in (one(got, "parallelism:md_angle_difference_deg", fdi=words["pairs"]["parallelism"][i]["pair"][0],
                  fdi2=words["pairs"]["parallelism"][i]["pair"][1]) for i in (0, 1)):
        assert f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken"
    level = one(got, "tad_sites:inter_radicular_mm:4", fdi=site["pair"][0], fdi2=site["pair"][1])
    width = one(got, "transverse:intermolar_crown_width_mm", jaw="upper")
    assert all(f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken" for f in (level, width))
    for i, (code_, reason) in enumerate((("inter_radicular_mm=null", "not_provided_by_module"),
                                         ("inter_radicular_mm=not_a_table", "value_not_taken"))):
        a, b = doc["structures"]["tad_sites"][i]["pair"]
        f = one(found, "tad_sites", fdi=a, fdi2=b)
        assert f["value"] is None and code_ in f["_nulls"]["value"]["codes"] and f["_nulls"]["value"]["reason"] == reason


def test_a_pair_one_table_lists_and_another_leaves_out_and_a_jaw_without_entries_are_said():
    """R5C-07, R5C-11: a pair of neighbouring teeth one of dental-ct's tables per pair lists and another does not - the
    central pairs its mini-screw sites leave out (its own scope), a pair its root proximity drops - is said for that
    table by the pair's two numbers (`<table>.<a>-<b>=no_entry`: the file's own tables compared, nothing computed); a
    jaw of the analysis's teeth with no entry in a table, a table it does not give and an entry that names no two teeth
    are said too."""
    doc = raw("dental-ct", "cbct_analysis")
    sites = {tuple(e["pair"]) for e in doc["structures"]["tad_sites"]}
    inter = {tuple(e["pair"]) for e in doc["pairs"]["interdental"]}
    found = made("dental-ct", "cbct_analysis", doc)
    out_of_scope = sorted(inter - sites)
    assert out_of_scope and sorted((f["entity"]["fdi"], f["entity"]["fdi2"]) for f in found
                                   if f["quantity"] == "tad_sites" and f["entity"]["kind"] == "tooth_pair") == out_of_scope
    a, b = out_of_scope[0]
    assert one(found, "tad_sites", fdi=a, fdi2=b)["_nulls"]["value"]["codes"] == [f"tad_sites.{a}-{b}=no_entry"]
    dropped = doc["pairs"]["root_proximity"].pop(3)["pair"]
    doc["structures"]["tad_sites"].append({"pair": [16, 16], "inter_radicular_mm": {"2": 3.0}})
    doc["pairs"]["parallelism"] = [e for e in doc["pairs"]["parallelism"] if e["pair"][0] // 10 in (1, 2)]
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "root_proximity", fdi=dropped[0], fdi2=dropped[1])["_nulls"]["value"]["codes"] == [
        f"root_proximity.{dropped[0]}-{dropped[1]}=no_entry"]
    assert one(found, "tad_sites", name="tad_sites")["_nulls"]["value"]["codes"] == ["tad_sites.pair=not_two_tooth_numbers"]
    assert one(found, "parallelism", kind="jaw")["_nulls"]["value"]["codes"] == ["parallelism.lower=no_entry"]
    for name in ("root_proximity", "tad_sites"):
        table = doc["pairs"] if name == "root_proximity" else doc["structures"]
        kept = table[name]
        table[name] = [e for e in kept if isinstance(e["pair"], list) and e["pair"][0] // 10 in (1, 2)]
        assert one(made("dental-ct", "cbct_analysis", doc), name, kind="jaw")["_nulls"]["value"]["codes"] == [
            f"{name}.lower=no_entry"]
        table[name] = kept
    doc["pairs"].pop("root_proximity")
    absent = one(made("dental-ct", "cbct_analysis", doc), "root_proximity", name="root_proximity")
    assert absent["value"] is None


def test_a_bone_level_dental_ct_gives_for_other_teeth_and_not_for_one_is_said_for_it():
    """R5C-08: a level below the crest the file gives the bone's thickness at for its other teeth and not for one tooth
    (dental-ct leaves a level too close to the apex out without a reason: request ЗК-29) is said for that tooth on both
    sides, never a silence."""
    doc = json.loads((MODULE_FIXTURES / "dental-ct/small_field/analysis.json").read_text(encoding="utf-8"))
    levels = {k: set((t.get("bone") or {}).get("thickness_below_crest") or {}) for k, t in doc["teeth"].items()
              if isinstance(t, dict)}
    allx = set().union(*levels.values())
    short = next(k for k, v in levels.items() if v and v != allx)
    found = made("dental-ct", "cbct_analysis", doc)
    for level in sorted(allx - levels[short], key=float):
        for side in ("buccal", "lingual"):
            f = one(found, f"bone_thickness_below_crest:{level}:{side}", fdi=int(short))
            assert f["value"] is None and f["_nulls"]["value"]["codes"] == [f"thickness_below_crest.{level}=no_entry"]


def test_a_value_of_dental_ct_that_is_no_number_or_no_point_is_the_platforms_refusal_never_its_null():
    """Д-206, RC5D-01, RC5D-02: in dental-ct's analysis and in its planner file, an envelope level, a root length or
    another value with a unit that holds anything but a number, and a point or a direction that is no three numbers (a
    root no file's hash), is the platform's refusal (`value_not_taken`, with what it is not) - never said as the
    module's null, never taken; the file and its other findings kept."""
    doc = raw("dental-ct", "cbct_analysis")
    key = next(k for k, t in doc["teeth"].items() if isinstance(t, dict) and isinstance(t.get("bone"), dict))
    env = doc["teeth"][key]["bone"]["envelope"]
    env["buccal"]["cervical"], env["lingual"]["middle"] = "wide", True
    for side, level in (("buccal", "cervical"), ("lingual", "middle")):
        env[side]["not_assessed"].pop(level, None)
    doc["teeth"][key]["axis"], doc["teeth"][key]["crown_tip"] = "up", {"x": 1}
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    for q, codes in (("bone_envelope:buccal:cervical", ["value_not_taken"]),
                     ("bone_envelope:lingual:middle", ["value_not_taken"]),
                     ("tooth:axis", ["axis=not_a_point", "value_not_taken"]),
                     ("tooth:crown_tip", ["crown_tip=not_a_point", "value_not_taken"])):
        f = one(found, q, fdi=int(key))
        assert f["value"] is None and f["_nulls"]["value"] == {"reason": "value_not_taken", "codes": codes}, q
    plan = raw("dental-ct", "cbct_planner_scan_frame")
    pk = next(k for k, t in plan["teeth"].items() if isinstance(t, dict) and t.get("axis") is not None)
    t = plan["teeth"][pk]
    t["root_length_mm"], t["axis"], t["center_of_resistance"] = "long", "up", [1.0, 2.0]
    t["envelope_mm"]["buccal"]["cervical"] = True
    t["files"]["sha256"]["root"] = 5
    found = FD.extract("dental-ct", "cbct_planner_scan_frame", plan)
    assert FD.problems("dental-ct", "cbct_planner_scan_frame", found) == []
    for q, codes in (("tooth:root_length_mm", ["value_not_taken"]), ("envelope:buccal:cervical", ["value_not_taken"]),
                     ("tooth:axis", ["axis=not_a_point", "value_not_taken"]),
                     ("tooth:center_of_resistance", ["center_of_resistance=not_a_point", "value_not_taken"]),
                     ("tooth:root", ["root=not_a_file", "value_not_taken"])):
        f = one(found, q, fdi=int(pk))
        assert f["value"] is None and f["_nulls"]["value"] == {"reason": "value_not_taken", "codes": codes}, q
    t["root_length_mm"] = True
    f = one(FD.extract("dental-ct", "cbct_planner_scan_frame", plan), "tooth:root_length_mm", fdi=int(pk))
    assert f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken"


def test_a_third_molar_dental_ct_gives_no_class_or_depth_for_is_said():
    """RC5D-08: dental-ct writes a third molar's Winter class and Pell and Gregory depth only beside its second molar
    and its jaw's frame - with neither, it writes neither and no reason (request ЗК-31): each said, never a silence."""
    doc = raw("dental-ct", "cbct_analysis")
    e = doc["structures"]["eruption"]["38"]
    for name in ("winter", "pell_gregory_depth", "winter_angle_deg"):
        e.pop(name, None)
        e["verdicts"].pop(name, None)
    found = made("dental-ct", "cbct_analysis", doc)
    for q in ("winter", "pell_gregory_depth"):
        f = one(found, f"eruption:verdict:{q}", fdi=38)
        assert f["value"] is None and f["verdicts"] == [] and f["_nulls"]["value"]["codes"] == [f"eruption.{q}=no_entry"]
    assert one(found, "eruption:verdict:status", fdi=38)["verdicts"]


def test_a_third_molars_class_and_depth_name_the_second_molar_they_are_measured_against():
    """RC5C-07: dental-ct measures a third molar's Winter class against its second molar's axis and its Pell and
    Gregory depth against that tooth's crown tip and CEJ: both verdicts name it (`measured_against=<n>`), so that no
    lens shows them where dental-ct withholds or limits that tooth's number; its status (below the occlusal plane) and
    its depth below the plane rest on no other tooth."""
    doc = raw("dental-ct", "cbct_analysis")
    found = made("dental-ct", "cbct_analysis", doc)
    eighths = [int(k) for k in doc["structures"]["eruption"] if int(k) % 10 == 8]
    assert eighths
    for t in eighths:
        for q in ("eruption:verdict:winter", "eruption:verdict:pell_gregory_depth"):
            assert f"measured_against={t - 1}" in one(found, q, fdi=t)["source_status"], (t, q)
        for q in ("eruption:verdict:status", "eruption:tip_below_plane_mm"):
            assert not [c for c in one(found, q, fdi=t)["source_status"] if c.startswith("measured_against=")], (t, q)


def test_dental_cts_axis_crown_tip_and_envelope_in_the_cbcts_frame_are_said_given_or_not():
    """Lens 3, B-1 and B-4: per tooth of dental-ct's analysis, whether its axis and its crown tip are given - never
    their coordinates -, and its envelope per side and level in the CBCT's frame: none while its margin is not
    approved (its own reasons), a number once it gives one, with the margin it took; each transverse width names the
    first molars it is measured between (R5C-14)."""
    doc = raw("dental-ct", "cbct_analysis")
    key = next(k for k, t in doc["teeth"].items() if isinstance(t, dict) and isinstance(t.get("bone"), dict))
    fdi = int(key)
    found = made("dental-ct", "cbct_analysis", doc)
    # never their coordinates (RC5C-01: a code turns "[", "," and a space into "_", so a list in a code would show no
    # "["): the point's codes are the number's and dental-ct's own marks alone, none holds a number of the point, and
    # no code of the whole file carries the point as a code would write it
    for name in ("axis", "crown_tip"):
        f = one(found, f"tooth:{name}", fdi=fdi)
        point = [str(x) for x in _flat(doc["teeth"][key][name])]
        assert f["value"] is True and f["evidence"] == [] and point
        assert all(c.startswith(("limited.", "not_assessed.numbering=")) for c in f["source_status"])
        assert not [c for c in f["source_status"] if any(x in c for x in point)]
        written = adapters.code(name, doc["teeth"][key][name]).split("=", 1)[1]
        assert not [c for g in found for c in g["source_status"] + g["evidence"] if written in c]
    env = doc["teeth"][key]["bone"]["envelope"]
    cell = one(found, "bone_envelope:buccal:cervical", fdi=fdi)
    assert cell["value"] is None and cell["_nulls"]["value"]["codes"] == [
        f"envelope.buccal.cervical={r}" for r in env["buccal"]["not_assessed"]["cervical"]]
    assert "margin_mm=null" in cell["source_status"]
    molars = doc["structures"]["transverse"]["upper"]["molars"]
    width = one(found, "transverse:intermolar_crown_width_mm", jaw="upper")
    assert [c for c in width["source_status"] if c.startswith("molar=")] == [f"molar={n}" for n in molars]
    # a width it leaves out of a jaw it gives (no crest found for a molar: no reason in its code) said, with the
    # molars (RC5C-03)
    gap = copy.deepcopy(doc)
    del gap["structures"]["transverse"]["upper"]["alveolar_width_apical_mm"]
    left = one(made("dental-ct", "cbct_analysis", gap), "transverse:alveolar_width_apical_mm", jaw="upper")
    assert left["value"] is None and left["_nulls"]["value"]["codes"] == [
        "transverse.upper.alveolar_width_apical_mm=no_entry"]
    assert [c for c in left["source_status"] if c.startswith("molar=")] == [f"molar={n}" for n in molars]
    # a difference of the jaws names both jaws' molars; a molar that is no tooth number is not said as one; with both
    # jaws given, a difference it does not give at a level said
    tr = copy.deepcopy(doc)
    tr["structures"]["transverse"]["lower"] = {"molars": [46, None], "intermolar_crown_width_mm": 45.1}
    tr["structures"]["transverse"]["upper_minus_lower_furcation_mm"] = 2.4
    got = made("dental-ct", "cbct_analysis", tr)
    diff = one(got, "transverse:upper_minus_lower_furcation_mm", name="transverse")
    assert [c for c in diff["source_status"] if c.startswith("molar=")] == [f"molar={n}" for n in molars] + ["molar=46"]
    assert [c for c in one(got, "transverse:intermolar_crown_width_mm", jaw="lower")["source_status"]
            if c.startswith("molar")] == ["molar=46"]
    apical = one(got, "transverse:upper_minus_lower_apical_mm", name="transverse")
    assert apical["value"] is None and apical["_nulls"]["value"]["codes"] == [
        "transverse.upper_minus_lower_apical_mm=no_entry"]
    lower = {f["quantity"]: f for f in got if f["entity"].get("jaw") == "lower" and f["quantity"].startswith("transverse:")}
    assert lower["transverse:alveolar_width_furcation_mm"]["_nulls"]["value"]["codes"] == [
        "transverse.lower.alveolar_width_furcation_mm=no_entry"]
    del tr["structures"]["transverse"]["lower"]
    assert not [f for f in made("dental-ct", "cbct_analysis", tr) if f["quantity"].startswith("transverse:upper_minus")
                and f["value"] is None and "no_entry" in str(f["_nulls"])]
    # its margin approved and the tooth reviewed (a later dental-ct): the value given, with the margin it took
    env["buccal"]["cervical"], env["margin_mm"] = 1.2, 0.5
    del env["buccal"]["not_assessed"]["cervical"]
    doc["teeth"][key]["axis"] = None
    doc["teeth"][key].setdefault("not_assessed", {})["crown_tip"] = ["dependency:crown"]
    found = made("dental-ct", "cbct_analysis", doc)
    cell = one(found, "bone_envelope:buccal:cervical", fdi=fdi)
    assert (cell["value"], cell["unit"]) == (1.2, "mm") and "margin_mm=0.5" in cell["source_status"]
    assert one(found, "tooth:axis", fdi=fdi)["_nulls"]["value"]["codes"] == ["axis=null"]
    tip = one(found, "tooth:crown_tip", fdi=fdi)
    assert tip["value"] is None and tip["_nulls"]["value"]["codes"] == ["crown_tip=dependency:crown"]


def test_dental_segs_zenith_and_landmarks_are_said_per_tooth_each_by_its_family_given_or_not():
    """Lens 3, B-1: per tooth of dental-seg's document, its cervical zenith given or not with its own reason, its
    landmarks - an empty list with no reason is no value (request ЗК-28) -, each landmark by its family, its position
    given or not (never its coordinates), with its id, name, provenance and confidence and its own null reasons, those
    of a landmark given included (R5C-09)."""
    doc = raw("dental-seg", "scan_segmentation")
    t = next(x for x in doc["teeth"] if isinstance(x.get("fdi"), int))
    found = made("dental-seg", "scan_segmentation", doc)
    z = one(found, "tooth:zenith", fdi=t["fdi"])
    assert z["value"] is None and z["_nulls"]["value"]["codes"] == [f"zenith={t['null_reasons']['zenith']}"]
    marks = one(found, "tooth:landmarks", fdi=t["fdi"])
    assert t["landmarks"] == [] and marks["value"] is None
    assert marks["_nulls"]["value"]["codes"] == ["landmarks=empty_list"]
    t["landmarks"] = [
        {"id": "L1", "family": "facial_axis", "name": None, "position": [1.0, 2.0, 3.0], "confidence": None,
         "provenance": "measured", "null_reasons": {"confidence": "not_calibrated"}},
        {"id": "L2", "family": "cusp", "name": "mesio_buccal", "position": None, "confidence": None,
         "provenance": None, "null_reasons": {"position": "not_detected"}}]
    found = made("dental-seg", "scan_segmentation", doc)
    assert one(found, "tooth:landmarks", fdi=t["fdi"])["source_status"][:1] == ["landmarks=2"]
    fa = one(found, "tooth:landmark:facial_axis", fdi=t["fdi"])
    assert fa["value"] is True and fa["source_status"][:5] == ["landmark=L1", "name=null", "provenance=measured",
                                                              "confidence=null", "null_reason.confidence=not_calibrated"]
    assert not any("1.0" in c or "[" in c for c in fa["source_status"] + fa["evidence"])
    cusp = one(found, "tooth:landmark:cusp", fdi=t["fdi"])
    assert cusp["value"] is None and cusp["_nulls"]["value"]["codes"] == ["position=not_detected"]
    assert FD.problems("dental-seg", "scan_segmentation", found) == []


def test_dental_cts_planner_file_in_the_scans_frame_says_each_point_given_or_not_with_its_marks():
    """Lens 2, A-3 and A-4: per tooth of dental-ct's planner file in a scan's frame - whether its root (by its
    sha256), apex or apices, axis, centre of resistance and CEJ are given (a point's coordinates are no value of a
    lens), its root length and number of roots, its envelope per side and level -, each with dental-ct's own marks and
    the tooth's limit of the registration it was carried with on every value; a tooth the file names only as not
    assessed is said with its reasons."""
    doc = json.loads((MODULE_FIXTURES / FIXTURES[("dental-ct", "cbct_planner_scan_frame")]).read_text(encoding="utf-8"))
    found = FD.extract("dental-ct", "cbct_planner_scan_frame", doc)
    assert {f["frame"] for f in found} == {"scan"} and FD.problems("dental-ct", "cbct_planner_scan_frame", found) == []
    t11 = doc["teeth"]["11"]
    reg = [f"limited.registration={r}" for r in t11["limited"]["registration"]]
    root = one(found, "tooth:root", fdi=11)
    assert root["value"] is True and root["evidence"] == [f"root={t11['files']['sha256']['root']}"]
    cres = one(found, "tooth:center_of_resistance", fdi=11)
    assert cres["value"] is True and cres["source_status"] == [
        f"limited.center_of_resistance={r}" for r in t11["limited"]["center_of_resistance"]] + reg
    assert one(found, "tooth:apex", fdi=11)["source_status"] == [f"apices={len(t11['apices'])}"] + reg
    assert (one(found, "tooth:root_length_mm", fdi=11)["value"], one(found, "tooth:n_roots", fdi=11)["value"]) == (
        t11["root_length_mm"], t11["n_roots"])
    assert all(reg[0] in f["source_status"] for f in found if f["entity"].get("fdi") == 11)
    # a root length dental-ct does not assess (its CEJ not found): no value, its reasons
    t16 = doc["teeth"]["16"]
    length = one(found, "tooth:root_length_mm", fdi=16)
    assert length["value"] is None and length["_nulls"]["value"]["codes"] == [
        f"root_length_mm={r}" for r in t16["not_assessed"]["root_length_mm"]]
    # the envelope: none until the user approves its margin
    env = [f for f in found if f["quantity"].startswith("envelope:") and f["entity"]["fdi"] == 11]
    assert len(env) == 6 and all(f["value"] is None and f["_nulls"]["value"]["codes"] == [
        "envelope_mm=param_pending:envelope_margin_mm"] for f in env)
    whole = one(found, "tooth", fdi=38)
    assert "38" not in doc["teeth"] and whole["value"] is None and whole["_nulls"]["value"]["codes"] == [
        f"38={r}" for r in doc["not_assessed"]["teeth.38"]]
    # a point it does not give: no value, said
    t11["center_of_resistance"] = None
    assert one(FD.extract("dental-ct", "cbct_planner_scan_frame", doc), "tooth:center_of_resistance", fdi=11)[
        "value"] is None


@pytest.mark.parametrize("change,problem", [
    (lambda e: e.update(namespace="dental-seg"), "a tooth outside its module's namespace"),
    (lambda e: e.pop("fdi2"), "a pair of teeth without both its numbers"),
    (lambda e: e.pop("namespace"), "a tooth outside its module's namespace"),
    (lambda e: e.update(fdi2=e["fdi"]), "a pair of one tooth twice"),
    (lambda e: e.update(kind="tooth"), "a second tooth number on what is no pair of teeth"),
])
def test_the_parser_holds_a_pair_of_teeth_to_its_modules_namespace_and_both_its_numbers(full_case, change, problem):
    """Lens 2 (Д-178): a pair of teeth is numbered by its module, in its namespace, by both its numbers, two different
    ones, and a second number belongs to a pair alone - a stored document that holds one otherwise is refused, as the
    findings check refuses such a file at its intake."""
    doc = copy.deepcopy(full_case)
    f = next(x for x in doc["findings"] if x["entity"]["kind"] == "tooth_pair")
    change(f["entity"])
    assert any(problem in p for p in case.problems(doc)), problem
    shaped = {k: v for k, v in f.items() if k not in ("finding_id", "result_id")}
    assert any(problem.split(" ", 1)[1] in p for p in FD.problems("dental-ct", "cbct_analysis", [{**shaped, "_nulls": {}}]))


# ------------------------------------------------------------------------------------- lens 4: implants (Д-211, Д-212)
def test_dental_cts_sites_of_missing_teeth_are_read_site_by_site_as_it_writes_them():
    """Lens 4, I-1 and I-6: dental-ct's sites of missing teeth, each a finding of the missing tooth's number resting on
    the numbering of its quadrant (`rests_on_quadrant`: R5E-01) - its state as dental-ct writes it (a site, an implant
    present: words its code writes, taken as written), its share of the gap between its quadrant's nearest present
    teeth said as dental-ct apportions it (by typical crown widths: R5E-04), for a site its bone's height, the ridge's
    width at each level and the distance from the crest to the canal (lower) or the sinus floor (upper) with their own
    marks and the site's suspicion only with a distance below the resolution (and with its verdict), its verdict as it
    stands - a length in millimetres, a number or the platform's refusal (R5E-05) - with what limits it and the margin
    it took; its points never read; a distance it does not write, a level that is none, widths that are no table, an
    entry that names no tooth and a tooth its inventory says is missing - or a third molar it says is absent - with no
    site said (R5E-03)."""
    doc = raw("dental-ct", "cbct_analysis")
    sites = {e["fdi"]: e for e in doc["structures"]["implant_sites"]}
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    s46 = sites[46]
    assert one(found, "implant_site:state", fdi=46)["value"] == "site"
    assert one(found, "implant_site:state", fdi=36)["value"] == "implant present"
    assert all(f["source_status"][-1:] == [f"rests_on_quadrant={f['entity']['fdi'] // 10}"] for f in found
               if f["quantity"].startswith("implant_site") and f["entity"]["kind"] == "tooth")
    for q, codes in (("mesiodistal_space_mm", ["basis=share_of_the_gap_by_typical_crown_widths"]),
                     ("bone_height_mm", []), ("crest_to_canal_mm", [])):
        f = one(found, f"implant_site:{q}", fdi=46)
        assert (f["value"], f["unit"], f["source_status"]) == (s46[q], "mm", codes + ["rests_on_quadrant=4"]), q
    assert [(f["quantity"].rsplit(":", 1)[1], f["value"]) for f in found if f["quantity"].startswith(
        "implant_site:ridge_width_mm:") and f["entity"]["fdi"] == 46] == sorted(s46["ridge_width_mm"].items(),
                                                                                  key=lambda kv: float(kv[0]))
    v = one(found, "implant_site:verdict:available_length_mm", fdi=46)
    assert v["value"] is None and v["unit"] == "mm" and v["verdicts"][0]["state"] == "disabled"
    assert v["source_status"] == ["limited_by=null", "safety_margin_mm=null", "rests_on_quadrant=4"]
    # an implant present: its state and space, no measurement of a site
    assert [f["quantity"] for f in found if f["entity"].get("fdi") == 36 and f["quantity"].startswith("implant_site")] \
        == ["implant_site:state", "implant_site:mesiodistal_space_mm"]
    # no point of a site read
    assert not [c for f in found if f["quantity"].startswith("implant_site") for c in f["source_status"] + f["evidence"]
                if "point" in c or "[" in c]
    # enabled (its margin approved): its length in millimetres, what limits it and the margin; a result that is no
    # number - a truth value, a word, a list - no value of a length: the platform's refusal (R5E-05)
    s46["verdicts"]["available_length_mm"]["status"] = "enabled"
    s46.update(available_length_mm=9.5, limited_by="canal", safety_margin_mm=2.0)
    v = one(made("dental-ct", "cbct_analysis", doc), "implant_site:verdict:available_length_mm", fdi=46)
    assert (v["value"], v["unit"]) == (9.5, "mm")
    assert v["source_status"] == ["limited_by=canal", "safety_margin_mm=2.0", "rests_on_quadrant=4"]
    for odd in (True, "long", [9.5], {"mm": 9.5}):
        s46["available_length_mm"] = odd
        v = one(made("dental-ct", "cbct_analysis", doc), "implant_site:verdict:available_length_mm", fdi=46)
        assert v["value"] is None and v["_nulls"]["value"]["reason"] == "value_not_taken", odd
        assert FD.value_ok("dental-ct", "cbct_analysis", v["quantity"], odd, "mm") is False, odd
    s46["available_length_mm"] = 9.5
    # an upper site whose crest reaches no sinus floor in its column (it writes no reason: ЗК-33), one whose distance
    # is below the resolution (the site's suspicion with it), a level of the ridge it found no bone at, widths that are
    # no table, an entry that names no tooth, a tooth its inventory says is missing with no site and a third molar it
    # says is absent (beyond its `implant_site_to_position`: no site, no reason)
    up = dict(s46, fdi=16, mesiodistal_space_mm=None, ridge_width_mm={"1": None, "3": 12.0})
    up.pop("crest_to_canal_mm")
    low = dict(s46, fdi=45, crest_to_canal_mm=None, suspicion="possible_contact",
               not_assessed={"crest_to_canal_mm": ["below_resolution"]}, ridge_width_mm=5)
    doc["structures"]["implant_sites"] += [up, low, {"fdi": "46"}]
    doc["inventory"]["missing"] = [46, 36, 26]
    doc["inventory"]["third_molars_absent"] = [18, 38]
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    sinus = one(found, "implant_site:crest_to_sinus_floor_mm", fdi=16)
    assert sinus["value"] is None and sinus["_nulls"]["value"]["codes"] == ["crest_to_sinus_floor_mm=no_entry"]
    assert one(found, "implant_site:mesiodistal_space_mm", fdi=16)["_nulls"]["value"]["codes"] == [
        "mesiodistal_space_mm=null"]
    assert one(found, "implant_site:ridge_width_mm:1", fdi=16)["_nulls"]["value"]["codes"] == ["ridge_width_mm.1=null"]
    assert one(found, "implant_site:ridge_width_mm:3", fdi=16)["value"] == 12.0
    canal = one(found, "implant_site:crest_to_canal_mm", fdi=45)
    assert canal["value"] is None and canal["source_status"] == ["suspicion=possible_contact", "rests_on_quadrant=4"]
    assert canal["_nulls"]["value"]["codes"] == ["crest_to_canal_mm=below_resolution"]
    assert "suspicion=possible_contact" not in one(found, "implant_site:bone_height_mm", fdi=45)["source_status"]
    assert "suspicion=possible_contact" in one(found, "implant_site:verdict:available_length_mm", fdi=45)["source_status"]
    widths = one(found, "implant_site:ridge_width_mm", fdi=45)
    assert widths["_nulls"]["value"] == {"reason": "value_not_taken", "codes": ["ridge_width_mm=not_a_table",
                                                                                "value_not_taken"]}
    assert one(found, "implant_site", name="implant_sites")["_nulls"]["value"]["codes"] == [
        "implant_sites.fdi=not_a_tooth_number"]
    for t in (26, 18, 38):
        f = one(found, "implant_site", fdi=t)
        assert f["_nulls"]["value"]["codes"] == [f"implant_sites.{t}=no_entry"], t
        assert f["source_status"] == [f"rests_on_quadrant={t // 10}"], t
    assert not [f for f in found if f["quantity"] == "implant_site" and f["entity"].get("fdi") in (46, 36)]


def test_the_marks_above_the_sites_and_the_roots_tables_go_with_each_of_their_findings():
    """R5E-12 (R5C-04's rule): a mark dental-ct puts above a whole table goes with every finding of it - a limit said with
    each value of its sites, which it keeps; a reason it is not assessed nulls every value of its roots, the relation
    and a tooth outside its scope included, and is said with each."""
    doc = raw("dental-ct", "cbct_analysis")
    doc.setdefault("limited", {})["structures.implant_sites"] = ["dependency:frame"]
    doc.setdefault("not_assessed", {})["structures.sinus_canal"] = ["dependency:crest"]
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    sites = [f for f in found if f["quantity"].startswith("implant_site") and f["entity"]["kind"] == "tooth"]
    assert sites and all("limited.implant_sites=dependency:frame" in f["source_status"] for f in sites)
    assert one(found, "implant_site:bone_height_mm", fdi=46)["value"] is not None
    roots = [f for f in found if f["quantity"].startswith(("root_to_sinus", "root_to_canal"))]
    assert {f["quantity"] for f in roots} >= {"root_to_sinus:min_root_distance_mm", "root_to_canal:verdict:relation",
                                              "root_to_sinus"}
    assert all(f["value"] is None and "sinus_canal=dependency:crest" in f["_nulls"]["value"]["codes"] for f in roots)


def test_dental_cts_roots_relation_to_the_sinus_and_the_canal_is_read_tooth_by_tooth():
    """Lens 4, I-2 and I-6: per tooth of dental-ct's scope, its root's and its apex's distance to the sinus (upper) or
    the canal (lower) of its side, each with its own marks and the tooth's suspicion only with a distance below the
    resolution, and its verdict `relation` as it stands (a result its code writes, taken as written - words with a
    space and parentheses included); its closest point never read; an entry of no structure it names refused alone."""
    doc = raw("dental-ct", "cbct_analysis")
    table = doc["structures"]["sinus_canal"]
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    for key, e in table.items():
        prefix = {"sinus": "root_to_sinus", "canal": "root_to_canal"}[e["structure"]]
        for q in ("min_root_distance_mm", "apex_distance_mm"):
            f = one(found, f"{prefix}:{q}", fdi=int(key))
            na = (e.get("not_assessed") or {}).get(q)
            assert f["value"] == (None if na else e[q]) and f["unit"] == "mm", (key, q)
            assert ("suspicion=possible_contact" in f["source_status"]) == bool(
                na and "below_resolution" in na and e.get("suspicion")), (key, q)
        assert one(found, f"{prefix}:verdict:relation", fdi=int(key))["verdicts"][0]["state"] == "disabled"
    assert not [c for f in found if f["quantity"].startswith("root_to_") for c in f["source_status"] if "point" in c]
    key = next(k for k, e in table.items() if e.get("suspicion"))
    e = table[key]
    e["verdicts"]["relation"]["status"] = "enabled"
    e["relation"] = "possible contact (below the resolution limit)"
    prefix = {"sinus": "root_to_sinus", "canal": "root_to_canal"}[e["structure"]]
    rel = one(made("dental-ct", "cbct_analysis", doc), f"{prefix}:verdict:relation", fdi=int(key))
    assert rel["value"] == "possible contact (below the resolution limit)" and "suspicion=possible_contact" in rel[
        "source_status"]
    e["relation"] = "very near"
    assert one(made("dental-ct", "cbct_analysis", doc), f"{prefix}:verdict:relation", fdi=int(key))["value"] is None
    e["structure"] = "nerve"
    found = made("dental-ct", "cbct_analysis", doc)
    odd = one(found, "sinus_canal", fdi=int(key))
    assert odd["_nulls"]["value"] == {"reason": "value_not_taken", "codes": ["structure=nerve", "value_not_taken"]}
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    # a root dental-ct relates to nothing (the sinus not in the segmentation, the tooth no root points): the record its
    # relation_or_not_assessed writes - every value not assessed with the reason, the relation too, no verdict, the
    # side - read value by value with that reason; the relation said, never a silence
    doc = raw("dental-ct", "cbct_analysis")
    key = next(k for k, e in doc["structures"]["sinus_canal"].items() if e["structure"] == "sinus")
    side = {"1": "right", "2": "left"}[key[0]]
    rec = {"structure": "sinus", "side": side, "not_assessed": {}}
    for k in ("min_root_distance_mm", "apex_distance_mm", "relation"):
        rec[k], rec["not_assessed"][k] = None, [f"not_found:sinus_{side}"]
    doc["structures"]["sinus_canal"][key] = rec
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    for k in ("min_root_distance_mm", "apex_distance_mm", "verdict:relation"):
        f = one(found, f"root_to_sinus:{k}", fdi=int(key))
        assert f["value"] is None and f["source_status"] == [f"side={side}"], k
        assert f["_nulls"]["value"] == {"reason": "not_provided_by_module",
                                        "codes": [f"{k.split(':')[-1]}=not_found:sinus_{side}"]}, k


def test_dental_segs_saddles_are_said_span_by_span_an_empty_list_no_value():
    """Lens 4, I-3: dental-seg's saddles - each edentulous span a finding of its arch with its `from_site` and `to_site`
    as codes, its own words (whether they are the span's first and last missing sites or its abutments it does not say:
    ЗК-34; R5E-11), and its length as it measures it; its code writes none yet, and an empty list with no reason among
    its null reasons says no absence (request ЗК-34): no value. The saddles of the test are ones dental-seg's schema
    takes (the intake's check: R5E-11)."""
    doc = raw("dental-seg", "scan_segmentation")
    found = made("dental-seg", "scan_segmentation", doc)
    empty = one(found, "edentulous:saddles", kind="arch")
    assert doc["edentulous"]["saddles"] == [] and empty["value"] is None
    assert empty["_nulls"]["value"]["codes"] == ["saddles=empty_list"]
    metric = {"value": 21.5, "unit": "mm", "status": "measured", "definition": "MP-TEST-SADDLE", "landmarks": [],
              "ci95": [20.9, 22.1], "null_reasons": {}}
    doc["edentulous"]["saddles"] = [{"from_site": 14, "to_site": 16, "length_mm": metric},
                                    {"from_site": 26, "to_site": 26, "length_mm": dict(
                                        metric, value=None, status=None, ci95=None,
                                        null_reasons={"value": "not_calibrated"})}]
    adapters._schema_check("dental-seg", "dental-seg-2.0.schema.json", doc)
    found = made("dental-seg", "scan_segmentation", doc)
    assert FD.problems("dental-seg", "scan_segmentation", found) == []
    spans = [f for f in found if f["quantity"] == "edentulous:saddle_length_mm"]
    assert [f["entity"]["kind"] for f in spans] == ["arch", "arch"]
    assert [f["source_status"][:2] for f in spans] == [["from_site=14", "to_site=16"], ["from_site=26", "to_site=26"]]
    assert (spans[0]["value"], spans[0]["unit"]) == (21.5, "mm")
    assert spans[0]["uncertainty"] == [{"kind": "ci95", "low": 20.9, "high": 22.1}]
    assert spans[1]["value"] is None and spans[1]["_nulls"]["value"]["codes"] == ["value=not_calibrated",
                                                                                  "status=null"]
    # one dental-seg's schema refuses (a saddle without its numbers) never reaches the extractor; should one, it is the
    # platform's refusal
    doc["edentulous"]["saddles"].append({"from_site": "x", "to_site": 16, "length_mm": metric})
    bad = one(made("dental-seg", "scan_segmentation", doc), "edentulous:saddles", kind="arch")
    assert bad["_nulls"]["value"] == {"reason": "value_not_taken", "codes": ["saddle=not_two_sites", "value_not_taken"]}


def test_dental_segs_ridge_and_its_own_reasons_are_said_as_given_or_not():
    """Lens 4, I-3 and I-5 (R5E-06, R5E-07): dental-seg's edentulous state with its own reason where it gives none, the
    ridge's crest line and the profile of its width and height said as given or not with its own reasons - never their
    points nor the profile's file; one its schema would refuse is the platform's refusal."""
    doc = raw("dental-seg", "scan_segmentation")
    jaw = doc["jaw"]
    doc["edentulous"] = {"state": None, "ridge_crest": None, "ridge_profile": None, "saddles": [], "kennedy": None,
                         "surveying": None, "denture_landmarks": [], "vibrating_line": None,
                         "null_reasons": {"state": "not_implemented_in_this_version",
                                          "ridge_crest": "not_implemented_in_this_version",
                                          "ridge_profile": "not_implemented_in_this_version",
                                          "kennedy": "not_implemented_in_this_version",
                                          "surveying": "not_requested", "vibrating_line": "not_derivable_from_scan"}}
    adapters._schema_check("dental-seg", "dental-seg-2.0.schema.json", doc)
    found = made("dental-seg", "scan_segmentation", doc)
    assert FD.problems("dental-seg", "scan_segmentation", found) == []
    for q in ("state", "ridge_crest", "ridge_profile"):
        f = one(found, f"edentulous:{q}", kind="arch", jaw=jaw)
        assert f["value"] is None and f["_nulls"]["value"] == {
            "reason": "not_provided_by_module", "codes": [f"edentulous.{q}=not_implemented_in_this_version"]}, q
    doc["edentulous"].update(state="partial", ridge_crest={"points": [[0.0, 1.0, 2.0], [3.0, 4.0, 5.0]],
                                                           "closed": False},
                             ridge_profile={"file": "profiles/ridge.json", "sha256": "0" * 64})
    found = made("dental-seg", "scan_segmentation", doc)
    for q, value in (("state", "partial"), ("ridge_crest", True), ("ridge_profile", True)):
        f = one(found, f"edentulous:{q}", kind="arch", jaw=jaw)
        assert f["value"] == value and f["source_status"] == [], q
    assert not [c for f in found if f["quantity"].startswith("edentulous:") for c in f["source_status"] + f["evidence"]
                if "profiles" in c or "ridge.json" in c or "[" in c]
    doc["edentulous"]["ridge_crest"] = {"points": [[0.0, 1.0]], "closed": False}
    f = one(made("dental-seg", "scan_segmentation", doc), "edentulous:ridge_crest", kind="arch", jaw=jaw)
    assert f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken"


def test_the_case_document_holds_dental_cts_relation_in_its_own_words(full_case):
    """Д-212: a result the contract lists is held as its module's code writes it - dental-ct's «possible contact (below
    the resolution limit)» has parentheses and 45 characters: the case document's schema and its parser take it, as they
    take no text the contract does not list for the quantity."""
    doc = copy.deepcopy(full_case)
    n, f = next((n, x) for n, x in enumerate(doc["findings"]) if x["quantity"] == "root_to_canal:verdict:relation")
    doc["null_reasons"].pop(f"/findings/{n}/value")                  # the verdict enabled: its result given
    f["value"] = "possible contact (below the resolution limit)"
    assert case.problems(doc) == []
    f["value"] = "possible contact (below the limit of what dental-ct resolves here)"
    assert case.problems(doc)


# ---------------------------------------------------------------------------------- lens 5: prosthodontics (Д-222)
def test_dental_cts_crown_root_and_bone_values_and_crown_tip_are_read_tooth_by_tooth():
    """Lens 5, P-2 and P-4: per tooth of dental-ct's analysis, its root's and its crown's lengths from the CEJ, their
    ratio, the root in bone, the CEJ to the crest, the bone support, the roots counted and the crown tip's signed
    distance to its jaw's occlusal plane - each as it writes it, with what it is (its definition as a code), its own
    marks (a CEJ not found or covered by a crown: none, with that reason; a plane borrowed from the opposing jaw: a
    limit) and the tooth's number's marks; a value it leaves out (no crest found) said, never a silence; one that is
    no number the platform's refusal."""
    doc = raw("dental-ct", "cbct_analysis")
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    units = dict(FD.CT_TOOTH_PROSTHETIC)
    for key, t in ((k, x) for k, x in doc["teeth"].items() if k.isdigit()):
        na = t.get("not_assessed") or {}
        for q, unit in units.items():
            f = one(found, f"tooth:{q}", fdi=int(key))
            assert f["unit"] == unit and f["value"] == (None if q in na else t.get(q)), (key, q)
            assert f["source_status"] == FD.CT_TOOTH_MEANING.get(q, []), (key, q)
            if q in na:
                assert f["_nulls"]["value"]["codes"] == [f"{q}={r}" for r in na[q]], (key, q)
    # the crown tip's sign as dental-ct's frame.py JawFrame.height says it («positive = beyond the plane towards the
    # opposing jaw»); the other definitions are held to dental-ct's own numbers below
    assert one(found, "tooth:tip_to_occlusal_plane_mm", fdi=16)["source_status"] == [
        "sign=positive_beyond_the_plane_towards_the_opposing_jaw"]
    # a value dental-ct marks not assessed is none whatever the file holds there (a CEJ it only estimates: tooth 16's)
    t16 = doc["teeth"]["16"]
    assert "root_length_mm" in t16["not_assessed"]
    t16["root_length_mm"] = 12.3
    planted = one(made("dental-ct", "cbct_analysis", doc), "tooth:root_length_mm", fdi=16)
    assert planted["value"] is None and planted["_nulls"]["value"]["codes"] == [
        f"root_length_mm={r}" for r in t16["not_assessed"]["root_length_mm"]]
    # a crest not found: dental-ct leaves the bone's values out - said; no number refused
    t = doc["teeth"]["11"]
    for q in ("root_in_bone_mm", "cej_to_crest_mm", "bone_support_pct"):
        t.pop(q, None)
        (t.get("not_assessed") or {}).pop(q, None)
    t["crown_root_ratio"], (t.get("not_assessed") or {}).pop("crown_root_ratio", None)
    t["crown_root_ratio"] = "long"
    found = made("dental-ct", "cbct_analysis", doc)
    for q in ("root_in_bone_mm", "cej_to_crest_mm", "bone_support_pct"):
        f = one(found, f"tooth:{q}", fdi=11)
        assert f["value"] is None and f["_nulls"]["value"]["codes"] == [f"{q}=no_entry"], q
    # with dental-ct's reason for the tooth's bone (its pipeline: no crest found, or no plane): said with each (R5F-04)
    t.setdefault("not_assessed", {})["bone"] = ["dependency:crest"]
    found = made("dental-ct", "cbct_analysis", doc)
    for q in ("root_in_bone_mm", "cej_to_crest_mm", "bone_support_pct"):
        f = one(found, f"tooth:{q}", fdi=11)
        assert f["_nulls"]["value"]["codes"] == [f"{q}=no_entry", "bone=dependency:crest"], q
    assert one(found, "tooth:root_length_mm", fdi=11)["value"] is not None          # the others are not the bone's
    del t["not_assessed"]["bone"]
    ratio = one(found, "tooth:crown_root_ratio", fdi=11)
    assert ratio["value"] is None and ratio["_nulls"]["value"]["reason"] == "value_not_taken"
    # a count of roots is a number: a word for it is refused, never taken as a category
    t["n_roots"] = "three"
    (t.get("not_assessed") or {}).pop("n_roots", None)
    roots = one(made("dental-ct", "cbct_analysis", doc), "tooth:n_roots", fdi=11)
    assert roots["value"] is None and roots["_nulls"]["value"]["reason"] == "value_not_taken"
    # a tooth whose number dental-ct limits: said with every value of it
    t["limited"]["numbering"] = ["qa_limited:numbering_check"]
    found = made("dental-ct", "cbct_analysis", doc)
    assert all("limited.numbering=qa_limited:numbering_check" in one(found, f"tooth:{q}", fdi=11)["source_status"]
               for q in units)
    # a tooth dental-ct measured against the opposing jaw's plane - on its analysis whose lower jaw, 37 and 38, borrows
    # the upper's (RC7C-01): its values from the plane limited `dependency:frame_lower`, said so; the tooth flagged
    # `frame_borrowed`, said with every value of it, its verdicts too - a lens holds what rests on it outside habitual
    # occlusion (RC5F-03) -, and with no other tooth's
    found = made("dental-ct", "cbct_analysis", ct_fixture("borrowed"))
    tip = one(found, "tooth:tip_to_occlusal_plane_mm", fdi=37)
    assert tip["value"] is not None and "limited.tip_to_occlusal_plane_mm=dependency:frame_lower" in tip["source_status"]
    borrowing = [f for f in found if f["entity"].get("fdi") in (37, 38) and f["entity"]["kind"] == "tooth"
                 and f["quantity"].startswith("tooth:")]
    assert {f["entity"]["fdi"] for f in borrowing} == {37, 38}
    assert all("frame_borrowed=lower" in f["source_status"] for f in borrowing)
    assert not [f for f in found if "frame_borrowed=lower" in f["source_status"] and f["entity"].get("fdi") not in (37, 38)]
    assert not [f for f in found if "frame_borrowed=upper" in f["source_status"]]


def test_dental_cts_restorations_are_read_a_crown_by_its_tooth_a_bridge_and_an_implant_by_their_place():
    """Lens 5, P-1 and P-4: dental-ct's restorations as it writes them - a crown a finding of the tooth it sits on, with
    the teeth in its ring; a bridge and an implant by their place in its table (an implant by no tooth number: dental-ct
    names its site nowhere), each with the tooth it touches most, a bridge with its abutments, an implant with its
    length and diameter, what they are and its teeth (held with it: R5F-13); their volumes and centroids never read; a
    table not given or not assessed, a part that is no list and an entry that is no restoration said; an entry whose
    teeth are no tooth numbers and a length that is no number refused - never shown with fewer numbers than it rests
    on (R5F-10)."""
    doc = raw("dental-ct", "cbct_analysis")
    rest = doc["restorations"]
    found = made("dental-ct", "cbct_analysis", doc)
    crown = one(found, "restoration:crown", fdi=rest["crowns"][0]["on_tooth"])
    assert crown["value"] is True and crown["source_status"] == [f"touches_tooth={x}" for x in rest["crowns"][0]["touches_teeth"]]
    implant = one(found, "restoration:implant", name="restorations")
    first = rest["implants"][0]
    teeth = ([f"on_tooth={first['on_tooth']}"] if "on_tooth" in first else []) + [
        f"touches_tooth={x}" for x in first["touches_teeth"]]
    assert implant["value"] is True and implant["source_status"] == ["implant=1"] + teeth
    for q, basis in (("length_mm", "extent_along_its_principal_axis"), ("diameter_mm", "cylinder_of_its_volume_and_length")):
        f = one(found, f"restoration:implant:{q}", name="restorations")
        assert (f["value"], f["unit"], f["source_status"]) == (first[q], "mm", ["implant=1"] + teeth + [f"basis={basis}"])
    assert not [c for f in found if f["quantity"].startswith("restoration") for c in f["source_status"]
                if c.startswith(("volume", "centroid")) or "[" in c or str(first["volume_mm3"]) in c]
    # a bridge on 14-16 with 15 between, a crown on no tooth, an implant touching 35 most without its length, one with
    # a word for its length; entries whose teeth are no tooth numbers
    rest["bridges"] = [{"volume_mm3": 900.0, "centroid": [1.0, 2.0, 3.0], "touches_teeth": [14, 15, 16], "on_tooth": 14,
                        "abutments": [14, 16]}]
    rest["crowns"] += [{"volume_mm3": 50.0, "centroid": [0.0, 0.0, 0.0], "touches_teeth": []},
                       {"volume_mm3": 50.0, "centroid": [0.0, 0.0, 0.0], "touches_teeth": [16], "on_tooth": "16"}]
    rest["implants"] += [
        {"volume_mm3": 80.0, "centroid": [0.0, 1.0, 0.0], "touches_teeth": [35, 36], "on_tooth": 35, "diameter_mm": 4.0},
        {"volume_mm3": 80.0, "centroid": [0.0, 1.0, 0.0], "touches_teeth": [], "length_mm": "long", "diameter_mm": 3.5},
        {"volume_mm3": 80.0, "centroid": [0.0, 1.0, 0.0], "touches_teeth": [35, 7], "length_mm": 9.0, "diameter_mm": 3.5},
        {"volume_mm3": 80.0, "centroid": [0.0, 1.0, 0.0], "touches_teeth": [35, True], "length_mm": 9.0, "diameter_mm": 3.5},
        {"volume_mm3": 80.0, "centroid": [0.0, 1.0, 0.0], "touches_teeth": 36, "length_mm": 9.0, "diameter_mm": 3.5}]
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    bridge = one(found, "restoration:bridge", name="restorations")
    assert bridge["source_status"] == ["bridge=1", "on_tooth=14", "abutment=14", "abutment=16", "touches_tooth=14",
                                       "touches_tooth=15", "touches_tooth=16"]
    crowns = [f for f in found if f["quantity"] == "restoration:crown" and f["entity"]["kind"] == "structure"]
    assert [(f["value"], f["source_status"]) for f in crowns] == [(True, ["crown=2"]), (None, ["crown=3"])]
    assert crowns[1]["_nulls"]["value"]["codes"] == ["restorations.crowns=teeth_not_tooth_numbers", "value_not_taken"]
    implants = [f for f in found if f["quantity"] == "restoration:implant"]
    assert [(f["value"], f["source_status"]) for f in implants] == [
        (True, ["implant=1"] + teeth), (True, ["implant=2", "on_tooth=35", "touches_tooth=35", "touches_tooth=36"]),
        (True, ["implant=3"]), (None, ["implant=4"]), (None, ["implant=5"]), (None, ["implant=6"])]
    assert all(f["_nulls"]["value"]["codes"] == ["restorations.implants=teeth_not_tooth_numbers", "value_not_taken"]
               for f in implants[3:])
    lengths = [f for f in found if f["quantity"] == "restoration:implant:length_mm"]
    assert [f["source_status"][0] for f in lengths] == ["implant=1", "implant=2", "implant=3"]    # a refused one: none
    assert lengths[1]["value"] is None and lengths[1]["_nulls"]["value"]["codes"] == ["length_mm=no_entry"]
    assert lengths[1]["source_status"][:4] == ["implant=2", "on_tooth=35", "touches_tooth=35", "touches_tooth=36"]
    assert lengths[2]["value"] is None and lengths[2]["_nulls"]["value"]["reason"] == "value_not_taken"
    # the table's own limits go with each restoration
    doc.setdefault("limited", {})["restorations"] = ["param_pending:restoration_rule"]
    limited = made("dental-ct", "cbct_analysis", doc)
    assert all("limited.restorations=param_pending:restoration_rule" in f["source_status"] for f in limited
               if f["quantity"].startswith("restoration:"))
    del doc["limited"]["restorations"]
    # a part that is no list, an entry that is no restoration
    rest["bridges"], rest["crowns"] = {"a": 1}, rest["crowns"] + [7]
    found = made("dental-ct", "cbct_analysis", doc)
    assert one(found, "restoration:bridge", name="restorations")["_nulls"]["value"] == {
        "reason": "value_not_taken", "codes": ["restorations.bridges=not_a_list", "value_not_taken"]}
    odd = [f for f in found if f["quantity"] == "restoration:crown" and f["_nulls"].get("value", {}).get("codes", [None])[0]
           == "restorations.crowns=not_an_entry"]
    assert [f["_nulls"]["value"]["codes"] for f in odd] == [["restorations.crowns=not_an_entry", "value_not_taken"]]
    # a result that gives the table empty and not assessed (a blocked one: dental-ct's blocked fixture), or none: one
    # finding with its reasons
    blocked = FD.extract("dental-ct", "cbct_analysis", json.loads(
        (MODULE_FIXTURES / "dental-ct/blocked/analysis.json").read_text(encoding="utf-8")))
    absent = one(blocked, "restoration", name="restorations")
    assert absent["value"] is None and absent["_nulls"]["value"]["codes"] == ["restorations=orientation_unconfirmed"]
    assert not [f for f in blocked if f["quantity"].startswith("restoration:")]
    del doc["restorations"]
    absent = one(made("dental-ct", "cbct_analysis", doc), "restoration", name="restorations")
    assert absent["value"] is None


def test_dental_cts_crown_root_and_bone_definitions_hold_on_its_own_numbers():
    """R5F-09: what each of a tooth's crown, root and bone values is (`basis=…`, `sign=…`, CT_TOOTH_MEANING) is held to
    dental-ct's own numbers in its research example, tooth by tooth - its CEJ's and crest's heights above the apex and
    the tooth's length (teeth.py measure_tooth) -, never to a copy of itself: each definition has its relation here, and
    each value dental-ct computes as a difference carries its sign."""
    doc = raw("dental-ct", "cbct_analysis")
    cej = lambda t: t["cej"]["height_mm"]                                         # noqa: E731
    crest = lambda t: t["crest"]["height_mm"]                                     # noqa: E731
    relations = {
        "basis=apex_to_cej_along_the_axis": (cej, 0.011),
        "basis=tooth_length_less_root_length": (lambda t: t["length_mm"] - cej(t), 0.021),
        "basis=crown_length_over_root_length": (lambda t: (t["length_mm"] - cej(t)) / cej(t), 0.011),
        "basis=apex_to_bone_crest_along_the_axis": (lambda t: min(crest(t), t["length_mm"]), 0.011),
        "basis=cej_to_bone_crest_along_the_axis": (lambda t: cej(t) - crest(t), 0.021),
        "basis=apex_to_crest_at_most_the_cej_over_apex_to_cej": (lambda t: 100.0 * min(crest(t), cej(t)) / cej(t), 0.15)}
    signs = {"sign=positive_with_the_crest_towards_the_apex": lambda t, v: (v > 0) == (crest(t) < cej(t))}
    # every value but the count of roots says what it is: a length, a ratio or a share one basis, the tip its sign
    # alone; dental-ct computes these as a difference: each carries its sign (RC5F-04)
    assert set(FD.CT_TOOTH_MEANING) == {q for q, _ in FD.CT_TOOTH_PROSTHETIC} - {"n_roots"}
    assert all(sum(c.startswith("basis=") for c in codes) == (q != "tip_to_occlusal_plane_mm")
               for q, codes in FD.CT_TOOTH_MEANING.items())
    assert [q for q, codes in FD.CT_TOOTH_MEANING.items() if any(c.startswith("sign=") for c in codes)] == [
        "cej_to_crest_mm", "tip_to_occlusal_plane_mm"]
    # the crown tip's distance and its sign held to dental-ct's own frames: (tip - origin) along its jaw's occlusal
    # direction, the opposite of `normal_superior` for the upper jaw (its frame.py JawFrame.occlusal and .height)
    tips = 0
    for key, t in ((k, x) for k, x in doc["teeth"].items() if k.isdigit()):
        v, fr = t.get("tip_to_occlusal_plane_mm"), doc["frames"].get(FD._jaw_of(int(key)))
        if v is None or not isinstance(fr, dict) or not FD._point(t.get("crown_tip")):
            continue
        n = [x * (-1 if FD._jaw_of(int(key)) == "upper" else 1) for x in fr["normal_superior"]]
        height = sum((a - b) * c for a, b, c in zip(t["crown_tip"], fr["origin"], n))
        assert abs(v - height) <= 0.05, (key, v, height)
        assert "sign=positive_beyond_the_plane_towards_the_opposing_jaw" in FD.CT_TOOTH_MEANING["tip_to_occlusal_plane_mm"]
        tips += 1
    assert tips > 20
    checked = 0
    for key, t in ((k, x) for k, x in doc["teeth"].items() if k.isdigit()):
        for q, codes in FD.CT_TOOTH_MEANING.items():
            v = t.get(q)
            if v is None or not isinstance(t.get("cej"), dict) or t["cej"].get("status") != "ok" or \
                    (q in FD.CT_TOOTH_BONE and not isinstance(t.get("crest"), dict)):
                continue
            for c in codes:
                if c.startswith("basis="):
                    rel, tol = relations[c]
                    assert abs(v - rel(t)) <= tol, (key, q, v, rel(t))
                    checked += 1
                elif q != "tip_to_occlusal_plane_mm":
                    assert signs[c](t, v), (key, q, v)
    assert checked > 100


def test_dental_segs_kennedy_class_surveying_denture_landmarks_and_vibrating_line_are_said_as_given_or_not():
    """Lens 5, P-1: dental-seg's Kennedy class as it estimates it - its modifications and the override as codes, its
    status and assumptions in its own words beside it (R5F-05: its control of its hazard H18; a class whose assumptions
    cannot be read refused) -, its surveying and its vibrating line given or not, its denture landmarks each by its name
    (never its geometry) - each with its own reason where it gives none; an empty list of landmarks no value (ЗК-37).
    Its examples' blocks and a block dental-seg's schema takes; what its schema refuses is refused here too (R5F-15)."""
    doc = raw("dental-seg", "scan_segmentation")
    jaw = doc["jaw"]
    found = made("dental-seg", "scan_segmentation", doc)
    ed_why = doc["edentulous"]["null_reasons"]
    for q in ("kennedy", "surveying", "vibrating_line"):
        f = one(found, f"edentulous:{q}", kind="arch", jaw=jaw)
        assert f["value"] is None and f["_nulls"]["value"]["codes"] == [f"edentulous.{q}={ed_why[q]}"], q
    assert one(found, "edentulous:denture_landmarks", kind="arch")["_nulls"]["value"]["codes"] == [
        "denture_landmarks=empty_list"]
    doc["edentulous"].update(
        # dental-seg's own example of the block (its docs/phase0/tools/build_schema.py)
        kennedy={"class": "II", "modifications": 1, "status": "estimated",
                 "assumptions": ["Applegate rules applied; unreplaced missing third molars ignored"],
                 "override": None, "null_reasons": {"override": "not_requested"}},
        surveying={"path_of_insertion": [0.0, 0.0, 1.0], "survey_line": {"file": "survey/line.ply", "sha256": "1" * 64},
                   "undercut_maps": {"0.25": {"file": "survey/u25.ply", "sha256": "2" * 64}, "0.5": None, "0.75": None},
                   "guide_plane_candidates": [], "null_reasons": {}},
        denture_landmarks=[{"name": "retromolar_pad_left", "geometry": [1.0, 2.0, 3.0], "confidence": 0.8,
                            "provenance": "estimated"}])
    adapters._schema_check("dental-seg", "dental-seg-2.0.schema.json", doc)
    found = made("dental-seg", "scan_segmentation", doc)
    assert FD.problems("dental-seg", "scan_segmentation", found) == []
    ken = one(found, "edentulous:kennedy", kind="arch", jaw=jaw)
    assert ken["value"] == "II" and ken["source_status"] == ["modifications=1", "status=estimated",
                                                              "override=not_requested"]
    assert ken["verdicts"] == [{"name": "kennedy", "state": "estimated", "codes": ["assumptions=1"], "values": {},
                                "text": ["Applegate rules applied; unreplaced missing third molars ignored"]}]
    sv = one(found, "edentulous:surveying", kind="arch", jaw=jaw)
    assert sv["value"] is True and sv["source_status"] == [
        "path_of_insertion=given", "survey_line=given", "undercut_maps.0.25=given", "undercut_maps.0.5=null",
        "undercut_maps.0.75=null", "guide_plane_candidates=0"]
    mark = one(found, "edentulous:denture_landmark:retromolar_pad_left", kind="arch", jaw=jaw)
    assert mark["value"] is True and mark["source_status"] == ["provenance=estimated", "confidence=0.8"]
    assert not [c for f in found if f["quantity"].startswith("edentulous:") for c in f["source_status"]
                if "Applegate" in c or "survey/" in c or "[" in c]
    # a class with no class: its own reason; its assumptions that are no words: the class refused, never shown without
    # them; a count of modifications that is no count, a table of maps that is none, candidates that are no list, a
    # vibrating line that is no line: not taken (what dental-seg's schema refuses)
    ken = doc["edentulous"]["kennedy"]
    for change, want in (({"class": None, "null_reasons": {"class": "low_confidence"}}, ["kennedy.class=low_confidence"]),
                         ({"assumptions": "Applegate"}, ["kennedy.assumptions=not_taken", "value_not_taken"]),
                         ({"assumptions": [7]}, ["kennedy.assumptions=not_taken", "value_not_taken"])):
        f = one(made("dental-seg", "scan_segmentation", dict(doc, edentulous=dict(doc["edentulous"], kennedy=dict(
            ken, **change)))), "edentulous:kennedy", kind="arch")
        assert f["value"] is None and f["_nulls"]["value"]["codes"] == want and f["verdicts"] == [], change
    odd = dict(doc["edentulous"], kennedy=dict(ken, modifications="two"),
               surveying=dict(doc["edentulous"]["surveying"], undercut_maps=[1], guide_plane_candidates={"a": 1}),
               vibrating_line=[1, 2])
    found = made("dental-seg", "scan_segmentation", dict(doc, edentulous=odd))
    assert one(found, "edentulous:kennedy", kind="arch")["source_status"][0] == "modifications=not_taken"
    assert one(found, "edentulous:surveying", kind="arch")["source_status"][2:] == [
        "undercut_maps.0.25=not_taken", "undercut_maps.0.5=not_taken", "undercut_maps.0.75=not_taken",
        "guide_plane_candidates=not_taken"]
    line = one(found, "edentulous:vibrating_line", kind="arch")
    assert line["value"] is None and line["_nulls"]["value"]["reason"] == "value_not_taken"
    odd["vibrating_line"] = {"points": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], "closed": False}
    assert one(made("dental-seg", "scan_segmentation", dict(doc, edentulous=odd)), "edentulous:vibrating_line",
               kind="arch")["value"] is True
    # a class dental-seg does not write: no value the case document holds; its own reason for a part it does not give
    doc["edentulous"]["kennedy"]["class"] = "V"
    doc["edentulous"]["surveying"]["null_reasons"] = {"survey_line": "not_implemented_in_this_version"}
    doc["edentulous"]["surveying"]["survey_line"] = None
    doc["edentulous"]["surveying"]["path_of_insertion"] = [0.0, 1.0]
    found = made("dental-seg", "scan_segmentation", doc)
    assert one(found, "edentulous:kennedy", kind="arch")["value"] is None
    assert one(found, "edentulous:surveying", kind="arch")["source_status"][:2] == [
        "path_of_insertion=not_taken", "survey_line=not_implemented_in_this_version"]
    # a landmark that is no entry, one whose name is no name of dental-seg's, one whose geometry is no point nor line:
    # each the platform's refusal, never left out; a line given
    doc["edentulous"]["denture_landmarks"] += [
        7, {"name": "Retromolar pad", "geometry": [0.0, 0.0, 0.0], "confidence": 0.5, "provenance": "estimated"},
        {"name": "tuberosity_left", "geometry": [1.0, 2.0], "confidence": 0.5, "provenance": "measured"},
        {"name": "mylohyoid_ridge_left", "geometry": {"points": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], "closed": False},
         "confidence": 0.5, "provenance": "measured"}]
    found = made("dental-seg", "scan_segmentation", doc)
    assert FD.problems("dental-seg", "scan_segmentation", found) == []
    odd = [f["_nulls"]["value"]["codes"] for f in found if f["quantity"] == "edentulous:denture_landmarks"]
    assert odd == [["denture_landmark=not_an_entry", "value_not_taken"], ["denture_landmark=not_named", "value_not_taken"]]
    tub = one(found, "edentulous:denture_landmark:tuberosity_left", kind="arch")
    assert tub["value"] is None and tub["_nulls"]["value"] == {"reason": "value_not_taken",
                                                                "codes": ["geometry=not_a_point_or_line", "value_not_taken"]}
    assert one(found, "edentulous:denture_landmark:mylohyoid_ridge_left", kind="arch")["value"] is True


def test_dental_segs_preparation_is_said_per_tooth_its_margin_by_its_segments_visibility():
    """Lens 5, P-5: a tooth's preparation as dental-seg gives it - given or not with its own reason (its code: not
    implemented in this version); given, its margin by its segments' visibility (counted, never their points), its
    insertion axis and its undercut and reduction maps given or not with their own reasons (never the axis or a file);
    a preparation dental-seg's schema takes."""
    doc = raw("dental-seg", "scan_segmentation")
    found = made("dental-seg", "scan_segmentation", doc)
    t = next(x for x in doc["teeth"] if isinstance(x.get("fdi"), int))
    first = one(found, "tooth:preparation", fdi=t["fdi"])
    assert first["value"] is None and first["_nulls"]["value"]["codes"] == [
        f"preparation={(t.get('null_reasons') or {}).get('preparation') or 'null'}"]
    seg = {"points": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], "visibility": "visible"}
    t["preparation"] = {"margin": [seg, dict(seg, visibility="obscured"), dict(seg)], "insertion_axis": [0.0, 0.0, 1.0],
                        "undercut_map": None, "reduction_map": {"file": "prep/red.ply", "sha256": "3" * 64},
                        "null_reasons": {"undercut_map": "not_requested"}}
    adapters._schema_check("dental-seg", "dental-seg-2.0.schema.json", doc)
    found = made("dental-seg", "scan_segmentation", doc)
    assert FD.problems("dental-seg", "scan_segmentation", found) == []
    assert one(found, "tooth:preparation", fdi=t["fdi"])["value"] is True
    margin = one(found, "tooth:preparation_margin", fdi=t["fdi"])
    assert margin["value"] is True and margin["source_status"] == ["visible=2", "obscured=1"]
    assert one(found, "tooth:insertion_axis", fdi=t["fdi"])["value"] is True
    assert one(found, "tooth:reduction_map", fdi=t["fdi"])["value"] is True
    under = one(found, "tooth:undercut_map", fdi=t["fdi"])
    assert under["value"] is None and under["_nulls"]["value"]["codes"] == ["undercut_map=not_requested"]
    assert not [c for f in found if f["quantity"].startswith(("tooth:prep", "tooth:insertion", "tooth:undercut",
                                                              "tooth:reduction")) for c in f["source_status"]
                if "prep/" in c or "[" in c]
    t["preparation"]["insertion_axis"] = [0.0, 1.0]
    odd = one(made("dental-seg", "scan_segmentation", doc), "tooth:insertion_axis", fdi=t["fdi"])
    assert odd["value"] is None and odd["_nulls"]["value"]["reason"] == "value_not_taken"
    # a margin with a segment that is none of dental-seg's - a visibility it does not write, a single point -: the
    # platform's refusal, its other segments never counted as the margin
    for bad in (dict(seg, visibility="unclear"), dict(seg, points=[[0.0, 0.0, 0.0]]), 7):
        t["preparation"]["margin"] = [dict(seg), bad]
        m = one(made("dental-seg", "scan_segmentation", doc), "tooth:preparation_margin", fdi=t["fdi"])
        assert m["value"] is None and m["source_status"] == [] and m["_nulls"]["value"] == {
            "reason": "value_not_taken", "codes": ["margin=null", "value_not_taken"]}, bad
    # dental-seg's own example: a tooth's preparation with its margin visible and interpolated, its maps' own reasons
    mixed = FD.extract("dental-seg", "scan_segmentation", json.loads(
        (MODULE_FIXTURES / "dental-seg/scan_upper_mixed.json").read_text(encoding="utf-8")))
    assert one(mixed, "tooth:preparation_margin", fdi=16)["source_status"] == ["visible=1", "interpolated=1"]
    assert one(mixed, "tooth:reduction_map", fdi=16)["_nulls"]["value"]["codes"] == ["reduction_map=no_bite_transform"]


def test_a_stored_case_whose_codes_or_module_words_could_carry_a_date_or_a_card_is_refused(full_case):
    """RC5G-07: the stored document's parser screens a finding's codes and a module's words on it as the intake does
    (findings.screened) - a Kennedy class's assumption, a norm's source, a code: a date or a card number in any is a
    problem of the case, said without repeating it (the problems go into the case's errors and its page's refusal)."""
    from dentalcase import case

    assert case.problems(full_case) == []
    with_words = next(i for i, f in enumerate(full_case["findings"]) if f["verdicts"])
    plain = next(i for i, f in enumerate(full_case["findings"]) if not f["verdicts"])
    for planted, change in (("2093", lambda d: d["findings"][with_words]["verdicts"][0]["text"].append(
                                "seen on 12 March 2093")),
                            ("4111", lambda d: d["findings"][with_words]["verdicts"][0]["text"].append(
                                "card 4111 1111 1111 1111")),
                            ("2093", lambda d: d["findings"][with_words]["verdicts"][0]["codes"].append(
                                "seen=30_nov_2093")),
                            ("2093", lambda d: d["findings"][plain]["source_status"].append("note=12.03.2093")),
                            ("4111", lambda d: d["findings"][plain]["evidence"].append("card=4111111111111111")),
                            # a code that is no name=value (the schema's pattern takes it)
                            ("nocode", lambda d: d["findings"][plain]["source_status"].append("nocode"))):
        doc = copy.deepcopy(full_case)
        change(doc)
        said = case.problems(doc)
        assert [x for x in said if "could carry a date or a card" in x], (planted, said)
        assert not [x for x in said if planted in x], (planted, said)


def test_a_schema_problem_of_a_stored_case_never_repeats_what_it_refuses(full_case):
    """Found while fixing RC5G-07: the parser's problems go into the case's errors and its page's refusal - a value the
    schema refuses (a code with a date in words, a name where a state stands, a property it does not know) is said by
    where it is and which rule it breaks, never repeated; a property a document lacks is named."""
    from dentalcase import case

    f = next(i for i, x in enumerate(full_case["findings"]) if not x["verdicts"])
    for planted, change in (("2093", lambda d: d["findings"][f]["source_status"].append("note=12 March 2093")),
                            ("Petrenko", lambda d: d["studies"][0].update(mandible_state="Petrenko")),
                            ("Petrenko", lambda d: d["studies"][0].update(Petrenko=True)),
                            # a key on the way to what it refuses, as the adapter screens a module file's
                            ("2093", lambda d: d["null_reasons"].update({"/seen_12_march_2093": {"codes": [7]}}))):
        doc = copy.deepcopy(full_case)
        change(doc)
        said = case.problems(doc)
        assert said and all(x.startswith("schema: ") for x in said), (planted, said)
        assert not [x for x in said if planted in x], (planted, said)
    doc = copy.deepcopy(full_case)
    del doc["studies"][0]["mandible_state"]
    assert "schema: studies/0: lacks mandible_state" in case.problems(doc)


# ------------------------------------------------------------------- lens 6: endodontics and restorative (Д-235, Д-236)
def _codes(found: list[dict], f: dict) -> list[str]:
    """A finding's null codes as the extractor gives them (its `_nulls`)."""
    return f["_nulls"].get("value", {}).get("codes", [])


def test_dental_cts_root_canal_filling_finding_is_read_as_it_writes_it():
    """Lens 6, E-3: dental-ct's root-canal filling finding as its analysis/findings.py root_filling writes it (F06) -
    its kind as written (the contract lists the two its code writes); for a filling in the root its extent along the
    axis and its end against the apex, each with what it is, the end's sign past the mean apex (`beyond_mean_apex`) and
    its own marks (below the resolution: not assessed), the kind's limit where the boundary of crown and root is only
    estimated said with each, and dental-ct's own limit of its rule with the kind and each measure - a post is not told
    apart from a filling (`limit=post_not_told_apart_from_filling`: R6-06); dense material in the crown said by its
    kind alone (its volume never read); a tooth with no entry said so (`root_filling=no_entry` - never «not treated»);
    an entry that is no entry, or a kind its code does not write - a word or a truth value or a number (R6-02) -, the
    platform's refusal; a mark above the filling said once with each measure (R6-13)."""
    doc = raw("dental-ct", "cbct_analysis")
    teeth = doc["teeth"]
    assert not [k for k, t in teeth.items() if "root_filling" in t]        # its phantom holds none
    teeth["11"]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 9.4, "closest_to_apex_mm": 1.2}
    teeth["12"]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 10.1,
                                   "closest_to_apex_mm": -0.6, "beyond_mean_apex": True}
    teeth["13"]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 8.0,
                                   "closest_to_apex_mm": None, "not_assessed": {"closest_to_apex_mm": ["below_resolution"]},
                                   "limited": {"kind": ["cej_not_found"]}}
    teeth["14"]["root_filling"] = {"kind": "dense material in the crown (restoration)", "volume_mm3": 3.2}
    teeth["15"]["root_filling"] = "yes"
    teeth["17"]["root_filling"] = {"kind": "obturated"}
    teeth["22"]["root_filling"] = {"kind": True}
    teeth["23"]["root_filling"] = {"kind": 1}
    teeth["16"]["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 7.5, "closest_to_apex_mm": 2.0}
    teeth["16"].setdefault("limited", {})["root_filling"] = ["a_test_reason"]
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    post = ["limit=post_not_told_apart_from_filling"]
    basis = {"extent_mm": ["basis=extent_of_its_dense_root_core_along_the_axis"],
             "closest_to_apex_mm": ["basis=apex_to_its_most_apical_point_along_the_axis",
                                    "sign=negative_past_the_mean_apex"]}
    for fdi, extent, closest, extra in ((11, 9.4, 1.2, []), (12, 10.1, -0.6, ["beyond_mean_apex=true"])):
        kind = one(found, "root_filling", fdi=fdi)
        assert kind["value"] == "root canal filling suspected" and kind["source_status"] == post
        e, c = one(found, "root_filling:extent_mm", fdi=fdi), one(found, "root_filling:closest_to_apex_mm", fdi=fdi)
        assert (e["value"], e["unit"], e["source_status"]) == (extent, "mm", basis["extent_mm"] + post)
        assert (c["value"], c["unit"], c["source_status"]) == (closest, "mm", basis["closest_to_apex_mm"] + post + extra)
    kind = one(found, "root_filling", fdi=13)
    assert kind["value"] == "root canal filling suspected"
    assert kind["source_status"] == ["limited.kind=cej_not_found"] + post
    e, c = one(found, "root_filling:extent_mm", fdi=13), one(found, "root_filling:closest_to_apex_mm", fdi=13)
    assert e["value"] == 8.0 and e["source_status"] == ["limited.kind=cej_not_found"] + basis["extent_mm"] + post
    assert c["value"] is None and _codes(found, c) == ["closest_to_apex_mm=below_resolution"]
    # a mark above the filling (here the tooth's own on it): on the way to its kind and to each measure, said once
    for q in ("root_filling", "root_filling:extent_mm", "root_filling:closest_to_apex_mm"):
        assert one(found, q, fdi=16)["source_status"].count("limited.root_filling=a_test_reason") == 1, q
    crown = one(found, "root_filling", fdi=14)
    assert crown["value"] == "dense material in the crown (restoration)"
    # what dental-ct's rule decided, and what it does not exclude - never «no root filling» (RC6-04, RC6C-01)
    assert crown["source_status"] == ["basis=less_than_root_min_mm3_of_it_below_the_crown_root_boundary",
                                      "limit=a_root_filling_under_root_min_mm3_not_excluded"]
    assert not [f for f in found if f["quantity"].startswith("root_filling:") and f["entity"]["fdi"] == 14]
    assert not [c for f in found if f["quantity"].startswith("root_filling") for c in f["source_status"] + _codes(found, f)
                if "volume" in c or "3.2" in c]
    for fdi, why in ((15, ["root_filling=not_an_entry", "value_not_taken"]), (17, ["value_not_taken"]),
                     (22, ["value_not_taken"]), (23, ["value_not_taken"])):
        f = one(found, "root_filling", fdi=fdi)
        assert f["value"] is None and _codes(found, f) == why and f["_nulls"]["value"]["reason"] == "value_not_taken"
    f = one(found, "root_filling", fdi=21)
    assert f["value"] is None and _codes(found, f) == ["root_filling=no_entry"]
    assert f["_nulls"]["value"]["reason"] == "not_provided_by_module"


def test_dental_cts_pulp_is_read_from_a_label_map_with_it_and_its_visibility_only_in_research_mode():
    """Lens 6, E-5: the pulp as dental-ct's analysis/findings.py pulp_info writes it on its phantom with the pulp
    labelled (its label schema v2: the fixtures `pulp/`) - its volume (its pulp labels' voxels) and the end of the visible
    canal against the apex, each with what it is and its own marks (below the resolution: not assessed, with its
    reasons); whether it found the pulp only in research mode, an experimental sign (F07) - in clinical mode not
    assessed with the file's own reason (`pulp_visibility=research_only`), whatever the tooth holds; a label map
    without the pulp (schema v1) said so (`pulp=no_entry`, `label_schema=v1`); a pulp below its minimum said with its
    reason; an entry that is no entry, or a finding that is no truth value, the platform's refusal."""
    research = json.loads((MODULE_FIXTURES / "dental-ct/pulp/research/analysis.json").read_text(encoding="utf-8"))
    clinical = json.loads((MODULE_FIXTURES / "dental-ct/pulp/clinical/analysis.json").read_text(encoding="utf-8"))
    assert research["label_schema"] == clinical["label_schema"] == "v2"
    for doc, mode in ((research, "research"), (clinical, "clinical")):
        found = made("dental-ct", "cbct_analysis", doc)
        assert FD.problems("dental-ct", "cbct_analysis", found) == []
        teeth = {int(k): t for k, t in doc["teeth"].items() if isinstance(t.get("pulp"), dict)}
        assert teeth and set(teeth) == {int(k) for k in doc["teeth"]}
        for fdi, t in teeth.items():
            v = one(found, "pulp:volume_mm3", fdi=fdi)
            assert (v["value"], v["unit"], v["source_status"]) == (t["pulp"]["volume_mm3"], "mm3",
                                                                   ["basis=its_pulp_labels_voxels"])
            c = one(found, "pulp:canal_end_to_apex_mm", fdi=fdi)
            assert c["source_status"] == ["basis=apex_to_the_pulps_most_apical_point_along_the_axis"]
            if t["pulp"]["canal_end_to_apex_mm"] is not None:
                assert (c["value"], c["unit"]) == (t["pulp"]["canal_end_to_apex_mm"], "mm")
            else:
                # below the resolution: what dental-ct also says of an end at or past the mean apex, said (RC6-04)
                assert c["value"] is None and _codes(found, c) == [
                    f"canal_end_to_apex_mm={r}" for r in t["pulp"]["not_assessed"]["canal_end_to_apex_mm"]] + [
                    "canal_end=below_resolution_includes_at_or_past_the_mean_apex"]
            d = one(found, "pulp:detected", fdi=fdi)
            assert d["source_status"] == ["sign=experimental"]
            if mode == "research":
                assert d["value"] is t["pulp"]["detected"] is True
            else:
                assert d["value"] is None and _codes(found, d) == ["pulp_visibility=research_only"]
        assert {f["entity"]["fdi"] for f in found if f["quantity"] == "pulp:canal_end_to_apex_mm"
                and f["value"] is not None} and {f["entity"]["fdi"] for f in found
                                                 if f["quantity"] == "pulp:canal_end_to_apex_mm" and f["value"] is None}
    # a label map without the pulp: its research fixture (schema v1)
    found = made("dental-ct", "cbct_analysis")
    f = one(found, "pulp", fdi=11)
    assert f["value"] is None and _codes(found, f) == ["pulp=no_entry", "label_schema=v1"]
    assert not [f for f in found if f["quantity"].startswith("pulp:")]
    # a pulp below its minimum in each mode, and entries the platform does not take
    for doc, reason in ((copy.deepcopy(research), "below_resolution"), (copy.deepcopy(clinical), "research_only")):
        doc["teeth"]["11"]["pulp"] = {"volume_mm3": None, "not_assessed": {"volume_mm3": [reason]}}
        doc["teeth"]["12"]["pulp"] = "found"
        doc["teeth"]["13"]["pulp"]["detected"] = "yes"
        found = made("dental-ct", "cbct_analysis", doc)
        f = one(found, "pulp:volume_mm3", fdi=11)
        assert f["value"] is None and _codes(found, f) == [f"volume_mm3={reason}"]
        f = one(found, "pulp", fdi=12)
        assert f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken"
        assert "pulp=not_an_entry" in _codes(found, f)
        f = one(found, "pulp:detected", fdi=13)
        assert f["value"] is None
        if reason == "below_resolution":            # research: the platform's refusal
            assert f["_nulls"]["value"]["reason"] == "value_not_taken" and "detected=not_a_truth_value" in _codes(found, f)
        else:                                       # clinical: the file's own reason wins
            assert _codes(found, f) == ["pulp_visibility=research_only"]
    # a result in clinical mode without that reason of its own (an earlier output of the module, say): no experimental
    # sign of it - its mode said, and whether it found the pulp there the platform's refusal (R6-03)
    doc = copy.deepcopy(clinical)
    del doc["not_assessed"]
    doc["teeth"]["11"]["pulp"]["detected"] = False
    found = made("dental-ct", "cbct_analysis", doc)
    f = one(found, "pulp:detected", fdi=11)
    assert f["value"] is None and f["_nulls"]["value"] == {"reason": "value_not_taken",
                                                         "codes": ["mode=clinical", "value_not_taken"]}
    f = one(found, "pulp:detected", fdi=12)
    assert f["value"] is None and f["_nulls"]["value"] == {"reason": "not_provided_by_module", "codes": ["mode=clinical"]}
    assert one(found, "pulp:volume_mm3", fdi=11)["value"] == clinical["teeth"]["11"]["pulp"]["volume_mm3"]


def test_dental_cts_sign_near_the_apex_is_read_only_from_research_mode_and_its_grey_values_never():
    """Lens 6, E-7: dental-ct's darker zone near the apex (analysis/findings.py periapical_lucency, F12) - research mode
    alone: its relative drop with what it is, an experimental sign (`sign=experimental`), never a grey value (they
    depend on the device: R-QA-16); in research mode a tooth with no entry said so (`periapical=no_entry`: no sign, or
    not looked at - it does not say which); in clinical mode not assessed with the file's own reason
    (`periapical_lucency=research_only`), whatever a tooth holds; an entry that is no entry the platform's refusal."""
    doc = raw("dental-ct", "cbct_analysis")
    assert doc["mode"] == "research" and not [k for k, t in doc["teeth"].items() if "periapical" in t]
    doc["teeth"]["11"]["periapical"] = {"relative_drop": 0.62, "_grey": {"inner_mean": 812, "bone_median": 1490}}
    doc["teeth"]["12"]["periapical"] = "dark"
    found = made("dental-ct", "cbct_analysis", doc)
    assert FD.problems("dental-ct", "cbct_analysis", found) == []
    f = one(found, "periapical:relative_drop", fdi=11)
    assert (f["value"], f["unit"], f["source_status"]) == (
        0.62, "ratio", ["basis=bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue", "sign=experimental"])
    assert not [c for x in found for c in x["source_status"] + _codes(found, x) if "812" in c or "1490" in c
                or "grey" in c]
    f = one(found, "periapical:relative_drop", fdi=12)
    assert f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken"
    assert "periapical=not_an_entry" in _codes(found, f)
    f = one(found, "periapical:relative_drop", fdi=13)
    assert f["value"] is None and _codes(found, f) == ["periapical=no_entry"]
    # a mark of dental-ct's status.py on a tooth's sign, as on any value of its file (it writes none there today; the
    # reasons here are the test's own): a limit said with the value, a reason it is not assessed nulling it
    for k, table in (("14", "limited"), ("15", "not_assessed")):
        doc["teeth"][k]["periapical"] = {"relative_drop": 0.4}
        doc["teeth"][k].setdefault(table, {})["periapical"] = ["a_test_reason"]
    found = made("dental-ct", "cbct_analysis", doc)
    f = one(found, "periapical:relative_drop", fdi=14)
    assert f["value"] == 0.4 and "limited.periapical=a_test_reason" in f["source_status"]
    f = one(found, "periapical:relative_drop", fdi=15)
    assert f["value"] is None and _codes(found, f) == ["periapical=a_test_reason"]
    # a result with no plane at all - dental-ct's own analysis of its phantom with 17, 27, 37 and 38 alone (RC7C-01): its
    # teeth.py writes each tooth's values from the plane null, with its reasons -: its protective filter is not applied
    # (every tooth looked at, a deep one too) - said with a sign (planted at 37 and 27, as its code writes one: its
    # phantom gives none) and beside a no entry, with the tooth's own reasons; in a result with its planes (above),
    # nothing said (RC6-02, RC6C-04)
    doc = ct_fixture("no_plane")
    assert doc["mode"] == "research" and not [k for k, t in doc["teeth"].items() if "periapical" in t]
    doc["teeth"]["37"]["periapical"] = {"relative_drop": 0.6}
    doc["teeth"]["27"]["periapical"] = {"relative_drop": 0.7}
    found = made("dental-ct", "cbct_analysis", doc)
    note = ["below_plane_skip_mm=not_applied", "tip_to_occlusal_plane_mm=dependency:occlusal_plane",
            "tip_to_occlusal_plane_mm=param_pending:min_teeth_plane"]
    for fdi, v in ((37, 0.6), (27, 0.7)):
        f = one(found, "periapical:relative_drop", fdi=fdi)
        assert f["value"] == v and f["source_status"] == [
            "basis=bone_shell_median_less_apex_zone_mean_over_bone_less_soft_tissue", "sign=experimental"] + note
    assert sorted(doc["teeth"]) == ["17", "27", "37", "38"]
    for k in ("17", "38"):
        f = one(found, "periapical:relative_drop", fdi=int(k))
        assert f["value"] is None and _codes(found, f) == ["periapical=no_entry"] + note, k
    clinical = raw_ct = json.loads((MODULE_FIXTURES / "dental-ct/clinical/analysis.json").read_text(encoding="utf-8"))
    assert raw_ct["not_assessed"]["periapical_lucency"] == ["research_only"]
    clinical["teeth"]["11"]["periapical"] = {"relative_drop": 0.62}
    found = made("dental-ct", "cbct_analysis", clinical)
    for k in clinical["teeth"]:
        f = one(found, "periapical:relative_drop", fdi=int(k))
        assert f["value"] is None and _codes(found, f) == ["periapical_lucency=research_only"], k
        assert f["_nulls"]["value"]["reason"] == "not_provided_by_module", k
    # an entry there that is no entry: the file's own reason wins, as for the pulp (R6-09)
    clinical["teeth"]["12"]["periapical"] = "dark"
    f = one(made("dental-ct", "cbct_analysis", clinical), "periapical:relative_drop", fdi=12)
    assert f["_nulls"]["value"] == {"reason": "not_provided_by_module", "codes": ["periapical_lucency=research_only"]}
    # a result in clinical mode without that reason of its own: no sign of it - its mode said, a value there the
    # platform's refusal (R6-03)
    del clinical["not_assessed"]
    found = made("dental-ct", "cbct_analysis", clinical)
    f = one(found, "periapical:relative_drop", fdi=11)
    assert f["value"] is None and f["_nulls"]["value"] == {"reason": "value_not_taken",
                                                         "codes": ["mode=clinical", "value_not_taken"]}
    f = one(found, "periapical:relative_drop", fdi=13)
    assert f["value"] is None and f["_nulls"]["value"] == {"reason": "not_provided_by_module", "codes": ["mode=clinical"]}


def test_dental_cts_apex_is_said_as_given_or_not_never_by_its_coordinates():
    """Lens 6, E-6: a tooth's apex in the CBCT's frame - the mean of its apices, said with their count (`apices=<n>`:
    a root's length is the tooth's, from that mean - R6-05) - given or not, never its coordinates nor theirs; anything
    there that is no point the platform's refusal (`apex=not_a_point`), apices that are no points said so."""
    doc = raw("dental-ct", "cbct_analysis")
    found = made("dental-ct", "cbct_analysis", doc)
    counts = set()
    for k, t in doc["teeth"].items():
        f = one(found, "tooth:apex", fdi=int(k))
        assert f["value"] is True and f["source_status"] == [f"apices={len(t['apices'])}"], k
        counts.add(len(t["apices"]))
    assert min(counts) >= 1 and max(counts) > 1          # its multi-rooted teeth among them
    doc["teeth"]["11"]["apex"] = [1.0, 2.0]
    doc["teeth"]["12"]["apices"] = [[1.0, 2.0, 3.0], "x"]
    found = made("dental-ct", "cbct_analysis", doc)
    f = one(found, "tooth:apex", fdi=11)
    assert f["value"] is None and f["_nulls"]["value"]["reason"] == "value_not_taken"
    assert "apex=not_a_point" in f["_nulls"]["value"]["codes"]
    f = one(found, "tooth:apex", fdi=12)
    assert f["value"] is True and f["source_status"] == ["apices=not_points"]


def test_a_tooths_number_marks_and_borrowed_plane_are_said_with_each_of_its_endodontic_values():
    """Lens 6, as every value of a tooth (RC5F-03): a tooth whose number dental-ct limits (its mark planted on 11), and
    one it measured against the opposing jaw's plane - 37, on its analysis whose lower jaw, 37 and 38, borrows the
    upper's, its pulp labelled (RC7C-01) -, said so with its root filling and its measures, its pulp's values, whether
    it found the pulp and its sign near the apex (a root filling and a sign planted on 11 and on 37, as its code writes
    them: its phantom gives neither) - a lens holds them by it, the page shows it - and no tooth's of the other jaw."""
    endo = ("root_filling", "root_filling:extent_mm", "root_filling:closest_to_apex_mm", "pulp:volume_mm3",
            "pulp:canal_end_to_apex_mm", "pulp:detected", "periapical:relative_drop")
    for variant, fdi, mark in (("pulp/research", 11, "limited.numbering=qa_limited:numbering_check"),
                               ("borrowed", 37, "frame_borrowed=lower")):
        doc = json.loads((MODULE_FIXTURES / f"dental-ct/{variant}/analysis.json").read_text(encoding="utf-8"))
        t = doc["teeth"][str(fdi)]
        t["root_filling"] = {"kind": "root canal filling suspected", "extent_mm": 9.0, "closest_to_apex_mm": 1.0}
        t["periapical"] = {"relative_drop": 0.5}
        if fdi == 11:
            t.setdefault("limited", {})["numbering"] = ["qa_limited:numbering_check"]
        else:
            assert t["frame_borrowed"] is True and doc["teeth"]["38"]["frame_borrowed"] is True
        found = made("dental-ct", "cbct_analysis", doc)
        for quantity in endo:
            assert mark in one(found, quantity, fdi=fdi)["source_status"], (fdi, quantity)
        teeth = (11,) if fdi == 11 else (37, 38)
        assert not [f for f in found if mark in f["source_status"] and f["entity"].get("fdi") not in teeth]
        if fdi == 37:                                   # 38, borrowing too: its pulp's values said so
            assert mark in one(found, "pulp:volume_mm3", fdi=38)["source_status"]


# the rows the extractor writes true where the module names what they are of (findings.py: dental-ct's inventory and
# restorations, dental-seg's tooth without a number) - true or none, as those said given or not (RC6-03, RC6C-03)
WRITTEN_TRUE = {("dental-ct", "cbct_analysis", "inventory:missing"),
                ("dental-ct", "cbct_analysis", "inventory:third_molar_absent"),
                ("dental-ct", "cbct_analysis", "inventory:unnumbered_teeth_left"),
                ("dental-ct", "cbct_analysis", "restoration:crown"), ("dental-ct", "cbct_analysis", "restoration:bridge"),
                ("dental-ct", "cbct_analysis", "restoration:implant"),
                ("dental-seg", "scan_segmentation", "tooth:unnumbered")}
# the rows of a part the module does not give - written with no value and its reasons alone (findings.py: `_ct_absent`,
# the pairs' and the sites' tables, an implant site's ridge widths that are no table, the pulp, a tooth's relation
# outside the module's scope, the planner file's tooth not assessed whole, dental-seg's empty saddles and denture
# landmarks) - none alone (RC6-03, RC6C-02)
WRITTEN_NONE = {("dental-ct", "cbct_analysis", q) for q in (
    "pulp", "bone", "eruption", "transverse", "airway", "interdental", "parallelism", "root_proximity", "tad_sites",
    "implant_site", "implant_site:ridge_width_mm", "sinus_canal", "root_to_sinus", "root_to_canal", "restoration")} | {
    ("dental-ct", "cbct_planner_scan_frame", "tooth"), ("dental-seg", "scan_segmentation", "edentulous:saddles"),
    ("dental-seg", "scan_segmentation", "edentulous:denture_landmarks")}
# the rows of no form of their own and no listed values that take a value no committed fixture gives - a verdict its
# module keeps disabled, a value its phantoms and examples do not give, one a test makes (MADE_BY_A_TEST): every other
# such row shows a value in a fixture (RC6C-02: a row written in one form alone and left unmarked shows none, and is
# not here)
VALUE_NOT_SHOWN = {("dental-ceph", "ceph_analysis", q) for q in ("rule:vertical_type", "rule:incisors")} | {
    ("dental-ct", "cbct_analysis", q) for q in (
        "periapical:relative_drop", "tooth:verdict:short_root", "tooth:verdict:bone_loss", "bone:verdict:thin_bone",
        "bone_envelope:*:*", "dehiscence_fenestration:*:verdict:*", "eruption:verdict:status",
        "transverse:upper_minus_lower_furcation_mm", "transverse:upper_minus_lower_apical_mm", "airway:verdict:*", "interdental:verdict:*", "implant_site:crest_to_sinus_floor_mm",
        "implant_site:verdict:available_length_mm", "implant_site:verdict:*", "root_filling:extent_mm",
        "root_filling:closest_to_apex_mm")} | {
    ("dental-ct", "cbct_planner_scan_frame", "envelope:*:*")} | {
    ("dental-seg", "scan_segmentation", q) for q in ("tooth:mesiodistal_width_mm", "tooth:crown_height_mm",
                                                     "arch_width:*", "edentulous:saddle_length_mm", "contact:gap_mm")}


def _every_fixtures_findings() -> dict:
    """{(module, kind): [finding, ...]} of every committed module fixture the extractor reads."""
    out = {}
    for key, name in FIXTURES.items():
        found = made(*key)
        for extra in MORE_FIXTURES.get(key, ()):
            found += FD.extract(*key, json.loads((MODULE_FIXTURES / extra).read_text(encoding="utf-8")))
        out[key] = found
    return out


def test_a_listed_value_is_one_of_its_words_and_one_of_a_form_that_form_alone():
    """R6-02, RC6-01, RC6-03, RC6C-03 (Д-240, Д-251, Д-254): a quantity whose values the contract lists takes one of them
    as written and nothing else - a truth value or a number there is no value of it (a root filling's kind `true` would
    read «treated: yes»), at intake and in a stored document. A row of a form of its own takes that form alone: `given`
    - true or none - on every row whose source says it is given or not and on those written true where the module names
    what they are of (`false` there would read «no crown»: dental-ct never says it); `truth` - true, false or none - on
    dental-ct's whether it found the pulp alone; `none` on a part the module does not give. None of these takes a unit -
    dental-ct's units asked after them."""
    import re

    given = re.compile(r"given( \([^)]*\))? or not")
    rows = [(k["module"], k["kind"], q) for k in FD.contract()["kinds"] for q in k["quantities"]]
    marked = {form: {(m, kind, q["pattern"]) for m, kind, q in rows if q.get(form) is True} for form in FD.FORMS}
    assert set(FD.FORMS) == {"given", "truth", "none"}
    assert marked["given"] == {(m, kind, q["pattern"]) for m, kind, q in rows if given.search(q["source"])} | WRITTEN_TRUE
    assert marked["truth"] == {("dental-ct", "cbct_analysis", "pulp:detected")}
    assert marked["none"] == WRITTEN_NONE
    assert all(sum(q.get(form) is True for form in FD.FORMS) <= 1 for _, _, q in rows)
    assert all(q.get(form) in (None, True) for _, _, q in rows for form in FD.FORMS)
    takes = {"given": (True, None), "truth": (True, False, None), "none": (None,)}
    for form, keys in marked.items():
        for m, kind, pattern in keys:
            quantity = pattern.replace("*", "x")
            assert FD.value_form(m, kind, quantity) == form, pattern
            for v in takes[form]:
                assert FD.value_ok(m, kind, quantity, v), (pattern, v)
            for v in {True, False, None} - set(takes[form]) | {"yes", "given", 3, 1, 0, 0.5}:
                assert not FD.value_ok(m, kind, quantity, v), (pattern, v)
            for v, unit in ((True, "mm"), (False, "mm"), (3.2, "mm"), (1, "ratio"), (None, "mm")):
                assert not FD.value_ok(m, kind, quantity, v, unit), (pattern, v, unit)
    listed = [(m, kind, q) for m, kind, q in rows if q.get("values")]
    assert listed and not {(m, kind, q["pattern"]) for m, kind, q in listed} & set().union(*marked.values())
    for m, kind, q in listed:
        quantity = q["pattern"].replace("*", "x")
        for v in q["values"]:
            assert FD.value_ok(m, kind, quantity, v) and FD._value(v, tuple(q["values"])) == v, (q["pattern"], v)
            assert not FD.value_ok(m, kind, quantity, v, "mm"), (q["pattern"], v)
        for v in (True, False, 1, 0, 2.5, "not_one_of_them"):
            assert not FD.value_ok(m, kind, quantity, v) and FD._value(v, tuple(q["values"])) is None, (q["pattern"], v)
        for v in (1, 2.5):
            assert not FD.value_ok(m, kind, quantity, v, "mm"), (q["pattern"], v)
        assert FD.value_ok(m, kind, quantity, None)
    # a quantity that lists none and has no form of its own: as before - a number, a truth value, a category; a value
    # of dental-ct's with a unit a finite number
    assert FD.value_ok("dental-ct", "cbct_analysis", "tooth:verdict:short_root", True)
    assert FD.value_ok("dental-seg", "scan_segmentation", "edentulous:state", "partial")
    assert FD.value_ok("dental-ct", "cbct_analysis", "tooth:root_length_mm", 12.4, "mm")
    assert not FD.value_ok("dental-ct", "cbct_analysis", "tooth:root_length_mm", True, "mm")


def test_every_row_of_the_contract_lists_its_values_has_a_form_or_shows_its_kind_of_value():
    """RC6C-02 (Д-254): a row written in one form alone must say so - else the parser takes any value there. Every row
    of the contract lists its values, has a form of its own, or shows a value of another kind in a committed fixture -
    or is named among the rows whose value no fixture gives (`VALUE_NOT_SHOWN`, kept to those); and no row a fixture
    shows only true (or none) for is left without the form `given`."""
    found = _every_fixtures_findings()
    rows = [(k["module"], k["kind"], q) for k in FD.contract()["kinds"] for q in k["quantities"]]
    unclassed, true_only = [], []
    for m, kind, q in rows:
        if q.get("values") or any(q.get(form) for form in FD.FORMS):
            assert (m, kind, q["pattern"]) not in VALUE_NOT_SHOWN, q["pattern"]
            continue
        values = [f["value"] for f in found[(m, kind)] if _matches(q["pattern"], f["quantity"]) and f["value"] is not None]
        if not values:
            unclassed.append((m, kind, q["pattern"]))
        elif all(v is True for v in values):
            true_only.append((m, kind, q["pattern"]))
    assert set(unclassed) == VALUE_NOT_SHOWN
    assert true_only == []


def test_each_endodontic_value_of_dental_ct_carries_what_it_is():
    """Lens 6 (as Д-233 for lens 5): every endodontic value of dental-ct's carries its definition - a basis, and the
    sign where it has one - as read from its code (findings.CT_ENDO_MEANING), whatever else the tooth holds."""
    assert set(FD.CT_ENDO_MEANING) == {"root_filling:extent_mm", "root_filling:closest_to_apex_mm", "pulp:volume_mm3",
                                       "pulp:canal_end_to_apex_mm", "pulp:detected", "periapical:relative_drop"}
    assert all(len([c for c in v if c.startswith("basis=")]) == (0 if q == "pulp:detected" else 1)
               for q, v in FD.CT_ENDO_MEANING.items())
    assert FD.CT_ENDO_MEANING["pulp:detected"] == FD.CT_ENDO_MEANING["periapical:relative_drop"][1:] == [
        "sign=experimental"]
