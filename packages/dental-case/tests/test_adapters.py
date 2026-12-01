"""The five read-only adapters on the modules' own outputs (PLT-ADP-01…04).

Each fixture is accepted by its module's adapter; a changed format, version or status, another module's file
and a file that is not JSON are refused with their codes; the modules' blocks and refusals reach the result
unchanged; every review status a module can write has a display status.
"""
from __future__ import annotations

import json
from importlib import resources

import pytest
import yaml

from dentalcase import adapters, vocab

from conftest import MODULE_FIXTURES, fixtures_index

KIND = {"dental-seg": "scan_segmentation", "dental-ceph": "ceph_analysis", "dental-photo": "photo_analysis"}
CT_KIND = {"analysis.json": "cbct_analysis", "planner.json": "cbct_planner_lps", "fusion.json": "cbct_fusion",
           "planner_scan_frame.json": "cbct_planner_scan_frame"}


def _kind(entry: dict) -> str:
    name = entry["file"].rsplit("/", 1)[1]
    if entry["module"] == "dental-ct":
        return CT_KIND[name]
    if entry["module"] == "dental-tmj-mri":
        return "tmj_findings" if "findings" in name else "tmj_flags"
    return KIND[entry["module"]]


@pytest.mark.parametrize("entry", fixtures_index(), ids=lambda e: e["file"])
def test_every_fixture_is_accepted_by_its_adapter(entry):
    r = adapters.read(entry["module"], MODULE_FIXTURES / entry["file"])
    assert r.accepted, r.rejection
    assert r.sha256 == entry["sha256"]
    assert r.fields["kind"] == _kind(entry)
    assert set(r.fields) == set(adapters.RESULT_FIELDS)
    assert r.fields["review"] in vocab.REVIEW_DISPLAY
    for name, value in r.fields.items():
        if value is None:
            assert name in r.nulls, f"{name} is null without a reason"
    for name, why in r.nulls.items():
        assert why["reason"] in vocab.NULL_REASONS, name


def _edited(tmp_path, module_file: str, edit) -> str:
    doc = json.loads((MODULE_FIXTURES / module_file).read_text(encoding="utf-8"))
    edit(doc)
    p = tmp_path / "edited.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return str(p)


def _rejection(module, path) -> str:
    r = adapters.read(module, path)
    assert not r.accepted and r.fields == {}
    return r.rejection["code"]


@pytest.mark.parametrize("module,fixture,edit,code", [
    ("dental-seg", "dental-seg/scan_upper_edentulous.json", lambda d: d.update(schema_draft="2.0.0-draft.4"), "unknown_version"),
    ("dental-seg", "dental-seg/scan_upper_edentulous.json", lambda d: d.update(schema_draft="2.0.0-draft.6"), "unknown_version"),
    ("dental-seg", "dental-seg/scan_upper_edentulous.json", lambda d: d.update(schema="dental-seg/3.0"), "unknown_format"),
    ("dental-seg", "dental-seg/scan_upper_edentulous.json", lambda d: d["meta"].update(status="checked"), "schema_invalid"),
    # the next result version of dental-ct (its schema is in the module, its outputs not yet written: README)
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(schema_version="ct_result.v3"), "unknown_version"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(schema_version="report.v1"), "unknown_format"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(surplus=1), "unexpected_keys"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.pop("qa"), "missing_keys"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d["review"].update(status="signed"), "unknown_status"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(study_kind="clinic"), "clinic_study_without_protocol"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(study_kind="hospital"), "unknown_status"),
    # a study id of no known form may be the clinic's (dentalct/ids.py): decision Г-5 holds for it too
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(study_kind="unvalidated"), "clinic_study_without_protocol"),
    # nested keys the platform relies on (dental-ct's own is_blocked() reads them)
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(qa={}), "missing_keys"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(qa=None), "schema_invalid"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d["qa"]["orientation"].pop("status"), "missing_keys"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d["qa"].update(orientation=[]), "schema_invalid"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d["qa"]["dentition"].pop("blocked"), "missing_keys"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(provenance=None), "schema_invalid"),
    ("dental-ct", "dental-ct/research/fusion.json", lambda d: d.update(upper=[]), "schema_invalid"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(review=None), "schema_invalid"),
    ("dental-ct", "dental-ct/research/planner.json", lambda d: d.update(review={}), "missing_keys"),
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(mode="clinical"), "schema_invalid"),
    # brief 5.3: `--renumber-from-scan` stays off
    ("dental-ct", "dental-ct/research/analysis.json",
     lambda d: d["provenance"]["inputs"].update(labels_renumbered_from_scan=True), "renumbered_from_scan"),
    # privacy rule 4: an identifier that is not a pseudonym is refused, never stored
    ("dental-ct", "dental-ct/research/analysis.json", lambda d: d.update(study_id="phantom:demo_P_2090-03-01_cbct"), "identifier_suspect"),
    ("dental-ceph", "dental-ceph/adult/ceph.json", lambda d: d.update(case_id="12345678"), "identifier_suspect"),
    ("dental-photo", "dental-photo/mvp-case-example.json", lambda d: d.update(case_id="demo_20900301"), "identifier_suspect"),
    ("dental-ceph", "dental-ceph/adult/ceph.json", lambda d: d.update(schema_version="1.22"), "unknown_version"),
    ("dental-tmj-mri", "dental-tmj-mri/tmj_flags.synthetic.json", lambda d: d.update(schema_version="0.6.0"), "unknown_version"),
    ("dental-tmj-mri", "dental-tmj-mri/tmj_flags.synthetic.json", lambda d: d.update(null_means="cleared"), "schema_invalid"),
    ("dental-photo", "dental-photo/mvp-case-example.json", lambda d: d.update(schema_version="1.3.0"), "unknown_version"),
    # the version before days_from_anchor (photo 0.3.0, schema 1.2.0; photo audit P2-01): refused, not read
    ("dental-photo", "dental-photo/mvp-case-example.json", lambda d: d.update(schema_version="1.1.0"), "unknown_version"),
])
def test_a_changed_file_is_refused_with_its_code(tmp_path, module, fixture, edit, code):
    assert _rejection(module, _edited(tmp_path, fixture, edit)) == code


@pytest.mark.parametrize("module", adapters.MODULES)
def test_a_file_that_is_not_json_is_refused(tmp_path, module):
    p = tmp_path / "x.json"
    p.write_bytes(b"\x89PNG not json")
    assert _rejection(module, p) == "not_json"


@pytest.mark.parametrize("module,fixture", [
    ("dental-ct", "dental-seg/scan_lower_ortho.json"),
    ("dental-seg", "dental-ceph/adult/ceph.json"),
    ("dental-photo", "dental-tmj-mri/tmj_findings.synthetic.json"),
    ("dental-ceph", "dental-photo/mvp-case-example.json"),
    ("dental-tmj-mri", "dental-ct/research/fusion.json"),
])
def test_another_modules_file_is_refused(module, fixture):
    assert _rejection(module, MODULE_FIXTURES / fixture) == "wrong_module"


def test_blocks_and_refusals_reach_the_result_unchanged():
    """PLT-ADP-04: the module's own codes, verbatim (`name=value`)."""
    ct = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/blocked/analysis.json").fields
    assert "blocked.rule=orientation" in ct["module_blocks"]
    assert "blocked.reasons=orientation_unconfirmed" in ct["module_blocks"]
    assert ct["laterality"]["side_confirmed"] is False
    seg = adapters.read("dental-seg", MODULE_FIXTURES / "dental-seg/scan_upper_mixed.json").fields
    assert {"meta.deferred_reason=primary_or_supernumerary", "tags=deferred",
            "quality.flags.review=numbering_uncertain"} <= set(seg["module_blocks"])
    flags = adapters.read("dental-tmj-mri", MODULE_FIXTURES / "dental-tmj-mri/tmj_flags.synthetic.json").fields
    # a `false` before review, or on a side nobody confirmed, clears nothing (step 0a request ЗК-08)
    assert any(b.startswith("false_before_review.") for b in flags["module_blocks"])
    photo = adapters.read("dental-photo", MODULE_FIXTURES / "dental-photo/intraoral_only.json").fields
    assert "warnings=PROTOCOL_INCOMPLETE" in photo["module_blocks"]
    assert "images.view_type=io_frontal_occlusion" in photo["contents"]
    full = adapters.read("dental-photo", MODULE_FIXTURES / "dental-photo/mvp-case-example.json").fields
    assert full["module_contradictions"] and all(c.startswith("contradictions.") for c in full["module_contradictions"])
    ct = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/research/analysis.json").fields
    assert any(b.startswith("flags.") for b in ct["module_blocks"])           # e.g. a possible root contact
    assert "qa.dentition.basis=age_unknown" in ct["module_blocks"]
    small = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/small_field/analysis.json").fields
    assert any(b.startswith("inventory.not_assessed.") for b in small["module_blocks"]) or \
        any(b.startswith("not_assessed.") for b in small["module_blocks"])


def test_the_mode_of_dental_ct_is_read_from_its_provenance():
    research = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/research/analysis.json").fields
    clinical = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/clinical/analysis.json").fields
    assert (research["mode"], clinical["mode"]) == ("research", "clinical")


def _status_enum(schema: dict, dotted: str) -> set:
    """The enum values at a dotted path of a schema, through local $refs and oneOf/anyOf/allOf."""
    def walk(node, path):
        while "$ref" in node:
            ref, node = node["$ref"], schema
            for part in ref[2:].split("/"):
                node = node[part]
        if not path:
            out = set(node.get("enum", []))
            for k in ("oneOf", "anyOf"):
                for alt in node.get(k, []):
                    out |= walk(alt, [])
            return out
        out = set()
        if path[0] in node.get("properties", {}):
            out |= walk(node["properties"][path[0]], path[1:])
        for k in ("oneOf", "anyOf", "allOf"):
            for alt in node.get(k, []):
                out |= walk(alt, path)
        return out

    return walk(schema, dotted.split("."))


def test_the_status_map_covers_every_status_a_module_schema_allows():
    """PLT-ADP-03: a status outside the table stops the intake, so the table holds every value the module's
    schema allows (dental-ct has no schema: the root test reads the values its code writes)."""
    sm = yaml.safe_load(resources.files("dentalcase").joinpath("status_map.yaml").read_text(encoding="utf-8"))
    for module, spec in sm["modules"].items():
        for schema_file, dotted in spec["fields"].items():
            if schema_file == "no_schema":
                continue
            schema = json.loads(resources.files("dentalcase").joinpath(
                f"module_schemas/{module}/{schema_file}").read_text(encoding="utf-8"))
            allowed = _status_enum(schema, dotted)
            assert allowed, f"{module}: no enum at {dotted}"
            assert allowed == set(spec["map"]), (module, allowed ^ set(spec["map"]))


def test_an_unknown_status_is_refused_not_guessed():
    with pytest.raises(adapters.Refused) as e:
        adapters.review_of("dental-photo", "approved_by_assistant")
    assert e.value.code == "unknown_status"


def _ct_with(tmp_path, edit) -> adapters.Read:
    return adapters.read("dental-ct", _edited(tmp_path, "dental-ct/research/analysis.json", edit))


@pytest.mark.parametrize("edit", [
    lambda d: d["qa"]["dentition"].update(blocked=True),               # rule 3.6, without a `blocked` key
    lambda d: d["qa"]["orientation"].update(status="unconfirmed"),     # side not trusted
    lambda d: d.update(blocked={"rule": "orientation", "reasons": ["orientation_unconfirmed"]}),
], ids=["dentition", "orientation", "blocked"])
def test_dental_cts_own_block_rule_withholds_the_whole_result(tmp_path, edit):
    """dental-ct's fail-safe is_blocked() (analysis/pipeline.py): any one of its three causes blocks the result."""
    r = _ct_with(tmp_path, edit)
    assert r.accepted and r.fields["whole_result_blocked"] is True


def test_the_blocked_fixture_without_its_blocked_key_is_still_blocked(tmp_path):
    r = adapters.read("dental-ct", _edited(tmp_path, "dental-ct/blocked/analysis.json", lambda d: d.pop("blocked")))
    assert r.accepted and r.fields["whole_result_blocked"] is True


def test_a_refusal_never_repeats_the_files_content(tmp_path):
    r = adapters.read("dental-ct", _edited(tmp_path, "dental-ct/research/analysis.json",
                                           lambda d: d.update(schema_version="ct_demo_20900101")))
    assert r.rejection == {"code": "unknown_version", "codes": ["schema_version=redacted"]}


def test_the_side_table_is_the_documents_own(tmp_path):
    seg = adapters.read("dental-seg", MODULE_FIXTURES / "dental-seg/scan_lower_ortho.json").fields
    doc = json.loads((MODULE_FIXTURES / "dental-seg/scan_lower_ortho.json").read_text())
    assert f"frames.side_table_version={doc['frames']['side_table_version']}" in seg["laterality"]["source_status"]


def test_photos_the_doctor_did_not_name_or_excluded_do_not_count(tmp_path):
    def exclude(d):
        for i in d["images"]:
            if i["view_type"].startswith("eo_frontal"):
                i["status"] = "excluded_by_doctor"
    r = adapters.read("dental-photo", _edited(tmp_path, "dental-photo/extraoral_only.json", exclude))
    assert r.accepted
    assert not any(c.startswith("images.view_type=") for c in r.fields["contents"])
    assert "images.eo_frontal_smile.status=excluded_by_doctor" in r.fields["module_blocks"]


def test_the_anonymisers_pseudonyms_pass_whatever_digits_they_hold(tmp_path):
    """8 symbols of A-Z and 0-9 with a letter (the case_id rule), alone or with a study suffix."""
    for value in ("A1234567", "K2024031"):
        r = adapters.read("dental-ceph", _edited(tmp_path, "dental-ceph/adult/ceph.json", lambda d: d.update(case_id=value)))
        assert r.accepted and r.fields["subject"]["pseudonym"] == value


# ------------------------------------------------------------------------------------------------ phase 2
def _edited_doc(module: str, fixture: str, edit) -> adapters.Read:
    doc = json.loads((MODULE_FIXTURES / fixture).read_text(encoding="utf-8"))
    edit(doc)
    return adapters.read_bytes(module, json.dumps(doc).encode())


def test_the_observations_the_registration_reads_are_the_modules_own_facts():
    seg = adapters.read("dental-seg", MODULE_FIXTURES / "dental-seg/scan_lower_ortho.json").fields["observations"]
    assert seg["jaw"] == "lower" and seg["teeth"] == [31, 41] and seg["mirror_flags"] == []
    assert seg["orientation_settled"] is True and set(seg["tooth_centroids"]) == {"31", "41"}
    ana = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/research/analysis.json").fields["observations"]
    assert ana["teeth_below_plane"] == [38] and 38 in ana["teeth"] and ana["occlusal_planes"] == ["lower", "upper"]
    fus = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/research/fusion.json").fields["observations"]
    assert fus["image_sha256"] == ana["image_sha256"] and fus["labels_sha256"] == ana["labels_sha256"]
    for module, fixture in (("dental-ceph", "dental-ceph/adult/ceph.json"),
                            ("dental-tmj-mri", "dental-tmj-mri/tmj_findings.synthetic.json"),
                            ("dental-photo", "dental-photo/mvp-case-example.json")):
        assert adapters.read(module, MODULE_FIXTURES / fixture).fields["observations"] in ({}, {"reference_3d": True})


@pytest.mark.parametrize("where", ["jaw", "tooth"])
def test_a_fusion_whose_transform_is_not_rigid_is_refused(where):
    def edit(doc):
        if where == "jaw":
            doc["upper"]["transform_scan_to_cbct"][0][0] *= -1          # a reflection
        else:
            t = next(iter(doc["lower"]["teeth"].values()))
            t["tooth_transform_scan_to_cbct"][1][1] = 2.0               # a scale
    r = _edited_doc("dental-ct", "dental-ct/research/fusion.json", edit)
    assert not r.accepted and r.rejection["code"] == "schema_invalid"


def test_a_scan_frame_file_whose_transform_is_not_rigid_is_refused():
    def edit(doc):
        next(iter(doc["teeth"].values()))["transform_cbct_to_scan"][3] = [0.0, 0.0, 1.0, 1.0]
    r = _edited_doc("dental-ct", "dental-ct/research/planner_scan_frame.json", edit)
    assert not r.accepted and r.rejection["code"] == "schema_invalid"


def test_a_scan_document_whose_two_frames_are_not_inverses_is_refused():
    def edit(doc):
        doc["frames"]["from_canonical"] = [[1.0, 0.0, 0.0, 5.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0],
                                           [0.0, 0.0, 0.0, 1.0]]
    r = _edited_doc("dental-seg", "dental-seg/scan_lower_ortho.json", edit)
    assert not r.accepted and r.rejection["code"] == "schema_invalid"


def test_a_tooth_flag_the_platform_does_not_know_is_never_read_as_none():
    geo = adapters.fusion_geometry(json.loads((MODULE_FIXTURES / "dental-ct/research/fusion.json").read_text()))
    assert {f for j in geo["jaws"].values() for t in j["teeth"].values() for f in t["flags"]} <= {"crown_fit", "moved"}
    assert adapters._flag("something new") == "unknown" and adapters._flag("crown fit 0.9 mm > 0.5 mm") == "crown_fit"


def _seg_obs(edit) -> dict:
    r = _edited_doc("dental-seg", "dental-seg/scan_lower_ortho.json", edit)
    assert r.accepted, r.rejection
    return r.fields["observations"]


def test_dental_segs_units_format_orientation_and_mirror_flags_are_read_as_written():
    """What the registration fails closed on is the document's own record: its mesh in millimetres as dental-seg found
    it, the mesh's format, the orientation dental-seg settled, its signs of a mirrored scan."""
    plain = _seg_obs(lambda d: None)
    assert (plain["units_mm"], plain["mesh_format"], plain["orientation_settled"], plain["mirror_flags"]) == \
        (True, "ply", True, [])
    assert _seg_obs(lambda d: d["frames"]["orientation"].update(uncertain=True))["orientation_settled"] is False
    assert _seg_obs(lambda d: d["frames"]["orientation"].update(cues_agree=False))["orientation_settled"] is False
    flag = {"code": "possibly_mirrored", "target": "scan", "severity": "review", "reason": "the arch reads mirrored"}
    assert _seg_obs(lambda d: d["quality"]["flags"].append(flag))["mirror_flags"] == ["possibly_mirrored"]
    assert _seg_obs(lambda d: d["mesh"].update(format="obj"))["mesh_format"] == "obj"
    assert _seg_obs(lambda d: d["mesh"].update(scale_to_mm=0.1))["units_mm"] is False
    assert _seg_obs(lambda d: d["mesh"].update(units_detected=None, scale_to_mm=None))["units_mm"] is False


def _ct_raw(fixture: str) -> dict:
    return json.loads((MODULE_FIXTURES / "dental-ct/research" / fixture).read_text(encoding="utf-8"))


def test_dental_cts_mirror_signs_and_withheld_quadrants_are_read_as_written():
    raw = _ct_raw("fusion.json")
    raw["lower"]["handedness"].update(dental_seg_flag=True, possibly_mirrored=True)
    raw["numbering_not_assessed"] = ["lower_right"]
    hand = adapters.fusion_geometry(raw)["jaws"]["lower"]["handedness"]
    assert hand["dental_seg_flag"] is True and hand["possibly_mirrored"] is True
    assert adapters.fusion_geometry(raw)["withheld_segments"] == ["lower_right"]
    r = adapters.read_bytes("dental-ct", json.dumps(raw).encode())
    assert r.accepted and "numbering_not_assessed=lower_right" in r.fields["module_blocks"]
    raw["numbering_not_assessed"] = ["lower_middle"]                 # no quadrant of dental-ct's words
    r = adapters.read_bytes("dental-ct", json.dumps(raw).encode())
    assert not r.accepted and r.rejection["code"] == "schema_invalid"


def test_a_fusion_of_one_jaw_and_a_planner_with_a_withheld_quadrant_are_read():
    """dental-ct writes a jaw's key only when the scan holds teeth of that jaw, and its planner file names the teeth
    it withholds (`not_assessed`): both are its own outputs (contract 0.3.0)."""
    raw = _ct_raw("fusion.json")
    del raw["upper"]
    r = adapters.read_bytes("dental-ct", json.dumps(raw).encode())
    assert r.accepted and r.fields["observations"]["jaws"] == ["lower"]
    assert set(adapters.fusion_geometry(raw)["jaws"]) == {"lower"}
    lps = _ct_raw("planner.json")
    lps["not_assessed"] = {"teeth.41": ["no_class:primary_tooth"]}
    assert adapters.read_bytes("dental-ct", json.dumps(lps).encode()).accepted


def test_dental_cts_scan_warnings_and_limited_registrations_are_screened_not_copied():
    raw = _ct_raw("fusion.json")
    raw["scan_inputs"][0]["warnings"] = ["status:auto", "something dental-ct says one day"]
    assert adapters.fusion_geometry(raw)["scan_inputs"][0]["warnings"] == ["status:auto", "unknown_warning"]
    sf = _ct_raw("planner_scan_frame.json")
    key = sorted(sf["teeth"])[0]
    sf["teeth"][key]["limited"] = {"registration": ["low_confidence", "param_pending:fusion_moved_flag", "new words"]}
    got = adapters.scan_frame_geometry(sf)["teeth"][int(key)]["limited_registration"]
    assert got == sorted(["low_confidence", "param_pending:fusion_moved_flag", "unknown"])
    sf["teeth"][key]["limited"] = {"registration": "low_confidence"}
    with pytest.raises(adapters.Refused):
        adapters.scan_frame_geometry(sf)


def test_the_analysis_says_which_numbers_dental_ct_withholds_and_which_teeth_are_below_the_plane():
    raw = _ct_raw("analysis.json")
    eruption = raw["structures"]["eruption"]
    # dental-ct lists a tooth there with its depth below the occlusal plane; an entry without one is not below it
    other = next(str(t) for t in sorted(int(f) for f in raw["teeth"]) if str(t) not in eruption)
    eruption[other] = {"tip_below_plane_mm": None, "status": None}
    below = sorted(int(f) for f, e in eruption.items() if (e or {}).get("tip_below_plane_mm") is not None)
    obs = adapters.read_bytes("dental-ct", json.dumps(raw).encode()).fields["observations"]
    assert obs["teeth_below_plane"] == below and int(other) not in below and below
    assert obs["numbering_withheld"] == []
    a, b = (str(t) for t in obs["teeth"][:2])
    raw["teeth"][a]["not_assessed"] = {"numbering": ["no_class:primary_tooth"]}
    raw["teeth"][b]["limited"] = {"numbering": ["tooth_out_of_place"]}
    obs = adapters.read_bytes("dental-ct", json.dumps(raw).encode()).fields["observations"]
    assert obs["numbering_withheld"] == sorted([int(a), int(b)])


def test_the_analysis_says_in_which_jaws_dental_ct_does_not_assess_the_missing_teeth():
    """Д-21: dental-ct's inventory names a jaw out of its field of view, or one with too few teeth to tell missing from
    out of view; a tooth its analysis lacks there is no absence. Without an inventory neither jaw is assessed."""
    full = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/research/analysis.json").fields["observations"]
    assert full["missing_not_assessed"] == {}
    small = adapters.read("dental-ct", MODULE_FIXTURES / "dental-ct/small_field/analysis.json").fields["observations"]
    assert small["missing_not_assessed"] == {"upper": ["missing_upper=out_of_fov"]}
    raw = _ct_raw("analysis.json")
    raw["inventory"]["not_assessed"] = {"missing_lower": ["dependency:teeth_lower"], "missing_upper": []}
    obs = adapters.read_bytes("dental-ct", json.dumps(raw).encode()).fields["observations"]
    assert obs["missing_not_assessed"] == {"upper": ["missing_upper=null"],
                                           "lower": ["missing_lower=dependency:teeth_lower"]}
    raw["inventory"] = None
    obs = adapters.read_bytes("dental-ct", json.dumps(raw).encode()).fields["observations"]
    assert obs["missing_not_assessed"] == {"upper": ["inventory=null"], "lower": ["inventory=null"]}
