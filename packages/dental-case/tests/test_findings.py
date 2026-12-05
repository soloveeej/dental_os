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
            ("dental-seg", "scan_segmentation"): "dental-seg/scan_lower_ortho.json",
            ("dental-photo", "photo_analysis"): "dental-photo/mvp-case-example.json",
            ("dental-tmj-mri", "tmj_findings"): "dental-tmj-mri/tmj_findings.synthetic.json"}


def raw(module: str, kind: str) -> dict:
    return json.loads((MODULE_FIXTURES / FIXTURES[(module, kind)]).read_text(encoding="utf-8"))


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


def test_the_contract_names_each_kind_once_with_its_frame():
    kinds = [(k["module"], k["kind"]) for k in FD.contract()["kinds"]]
    assert len(kinds) == len(set(kinds)) and set(kinds) == set(FD.EXTRACT) == set(FIXTURES)
    assert {k["frame"] for k in FD.contract()["kinds"]} <= set(vocab.FINDING_FRAMES)


# the module's other examples (each read too), and the rows only a test of a changed example makes - each such test
# names its row and follows the module's own code path for it
MORE_FIXTURES = {("dental-ct", "cbct_analysis"): ("dental-ct/blocked/analysis.json", "dental-ct/clinical/analysis.json",
                                                 "dental-ct/small_field/analysis.json"),
                 ("dental-seg", "scan_segmentation"): ("dental-seg/scan_upper_edentulous.json",
                                                       "dental-seg/scan_upper_mixed.json"),
                 ("dental-photo", "photo_analysis"): ("dental-photo/extraoral_only.json",
                                                      "dental-photo/intraoral_only.json")}
MADE_BY_A_TEST = {("dental-ct", "cbct_analysis"): {
    "airway": "test_a_part_dental_ct_does_not_give_is_one_finding_with_its_reasons",
    "inventory:unnumbered_teeth_left": "test_dental_ct_teeth_it_leaves_without_a_number_are_said",
    "transverse:upper_minus_lower_furcation_mm": "test_dental_cts_transverse_table_is_read_jaw_by_jaw",
    "transverse:upper_minus_lower_apical_mm": "test_dental_cts_transverse_table_is_read_jaw_by_jaw"}}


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
    # limited above a value: the value stays, said with its limit; not assessed above it: no value, whatever is there
    k = next(k for k, x in doc["teeth"].items() if isinstance(x, dict) and isinstance(x.get("bone"), dict))
    doc["teeth"][k].setdefault("limited", {})["bone"] = ["dependency:frame_upper"]
    level = next(iter(doc["teeth"][k]["bone"]["thickness_below_crest"]))
    f = one(made("dental-ct", "cbct_analysis", doc), f"bone_thickness_below_crest:{level}:buccal", fdi=int(k))
    src = doc["teeth"][k]["bone"]["thickness_below_crest"][level]["buccal"]["thickness_mm"]
    assert f["value"] == src and "limited.bone=dependency:frame_upper" in f["source_status"]
    doc["teeth"][k].setdefault("not_assessed", {})["bone"] = ["dependency:frame_upper"]
    f = one(made("dental-ct", "cbct_analysis", doc), f"bone_thickness_below_crest:{level}:buccal", fdi=int(k))
    assert f["value"] is None and "bone=dependency:frame_upper" in f["_nulls"]["value"]["codes"]
    # a tooth whose number it limits: said with each of its values
    doc["teeth"][k]["limited"]["numbering"] = ["qa_limited:numbering_check"]
    f = one(made("dental-ct", "cbct_analysis", doc), "tooth:angulation_deg", fdi=int(k))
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
    # its example gives no measurement yet; whether the jaw has teeth it does say
    assert found and all(f["value"] is None for f in found if f["quantity"] != "edentulous:state")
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
                                            ("edentulous:state", "seen_30_nov_2026")])
def test_the_parser_refuses_a_value_its_modules_contract_does_not_take(full_case, quantity, value):
    """Д-166 (the re-check of phase 5, RC5-04): a stored document holding, for a quantity whose values the contract
    lists, a value it does not list - or, for another, a text that is no category the screen of notes passes - is
    refused, as its builder never makes one (the case's schema alone bounds the text, not its sense)."""
    doc = copy.deepcopy(full_case)
    f = next(x for x in doc["findings"] if x["quantity"] == quantity)
    f["value"] = value
    assert any("a value its module's contract does not take" in p for p in case.problems(doc)), (quantity, value)
