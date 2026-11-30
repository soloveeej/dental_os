"""Phase 2 - one coordinate system (docs/phase2.md): dental-ct's fusion of each scan visit with the CBCT, run by the
orchestrator, and what the platform derives from it - checks, levels, identity, side, time, the frames, the links,
the tooth map and the contradictions - on the planted faults of section 11.

The data are the modules' own: `scripts/make_phantom_scans.py` makes dental-ct's phantom (an asymmetric lower arch)
and scans of it whose dental-seg documents dental-seg's own `import-v1` writes; the orchestrator then runs the real
`dentalct analyze`, once for the study and once per scan visit with `--scan`. Every parameter a check needs is set
here, inside the tests (status `test`): the shipped file sets none."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from dentalcase import (build, capabilities, case, declare, frames as FR, intake, manifest, orchestrate,
                        page, params as P, registration, roles, synthetic)

from conftest import PACKAGE

CLINICIAN = roles.Actor("clinician", "clin-01")
VARIANTS = ("right", "right_auto", "mirrored", "other")
STUDY = {v: "scan-" + v.replace("_", "-") for v in VARIANTS}
CT = "cbct-a"
# test values only (docs/phase2.md): a bound the right scan's fit is within, and one it is not
TEST = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=1.0, cycle_closure_mm=0.01,
                         max_layer_age_days=30)
TIGHT = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.05, scan_cbct_crown_fit_p95_mm=0.1, cycle_closure_mm=0.01,
                          max_layer_age_days=30)


# DENTAL_CASE_PHASE2_CACHE (the deliberate breakages, scripts/breakages_phase2.py): a folder that keeps the made
# scans and the fused case between runs; the case is copied and built again by the code under test, never trusted
CACHE = os.environ.get("DENTAL_CASE_PHASE2_CACHE")


@pytest.fixture(scope="session")
def scans(tmp_path_factory) -> Path:
    out = Path(CACHE) / "scans" if CACHE else tmp_path_factory.mktemp("phantom_scans")
    if not (out / "made.json").is_file():
        subprocess.run([sys.executable, str(PACKAGE / "scripts" / "make_phantom_scans.py"), str(out)], check=True,
                       capture_output=True)
    return out


def take_in(scans: Path, root: Path, variants=VARIANTS, ct_files=("vol", "lab", "rec"), days=None) -> Path:
    """A case of the phantom CBCT and the scan visits, through the intake: each mesh and its dental-seg document
    answered into the visit's study; the declarations for every study."""
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    inbox, case_dir = root / "inbox", root / "case"
    answers = {}

    def put(src: Path, name: str, role, study):
        raw = src.read_bytes()
        (inbox / name).parent.mkdir(parents=True, exist_ok=True)
        (inbox / name).write_bytes(raw)
        answers[hashlib.sha256(raw).hexdigest()] = {k: v for k, v in (("role", role), ("study", study)) if v}

    ct = {"vol": ("phantom-asym_cbct.nii.gz", "ct/demo_20900101.nii.gz", "cbct"),
          "lab": ("phantom-asym_cbct_labels.nii.gz", "ct/demo_labels_20900101.nii.gz", "cbct_labels"),
          "rec": ("phantom-asym_cbct_phantom.json", "ct/demo_record.json", "cbct_record")}
    for part in ct_files:
        src, name, role = ct[part]
        put(scans / "cbct" / src, name, role, CT)
    for v in variants:
        for jaw, sid in made["variants"][v]["scan_ids"].items():
            put(scans / "scans" / v / f"{sid}.ply", f"scans/{v}/demo_{jaw}_20900101.ply", f"intraoral_scan_{jaw}",
                STUDY[v])
            put(scans / "scans" / v / f"{sid}.json", f"scans/{v}/demo_{jaw}_20900101.json", None, STUDY[v])
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": answers}, CLINICIAN)
    studies = [k for k, (m, _) in manifest.study_modalities(case_dir).items() if m != "attachment"]
    declare.declare(case_dir, CLINICIAN, dentition_stage={k: "permanent" for k in studies}, sex="female",
                    age_at_study={k: (29, "years") for k in studies},
                    days_from_anchor=days if days is not None else {k: 0 for k in studies})
    return case_dir


@pytest.fixture(scope="session")
def fused(scans, tmp_path_factory):
    """One case: the CBCT and the four scan visits, run by the orchestrator with the real dental-ct."""
    root = tmp_path_factory.mktemp("fused")
    kept = Path(CACHE) / "fused" if CACHE else None
    if kept is not None and (kept / "case").is_dir():
        shutil.copytree(kept / "case", root / "case", symlinks=True)
        case_dir = root / "case"
        doc = manifest.refresh(case_dir)              # the case built again by the code under test
        return case_dir, doc
    case_dir = take_in(scans, root)
    doc = orchestrate.run(case_dir, CLINICIAN)
    if kept is not None:
        shutil.copytree(case_dir, kept / "case", symlinks=True)
    return case_dir, doc


def copy_of(fused, tmp_path: Path) -> Path:
    """A copy of the fused case, for a test that changes it."""
    shutil.copytree(fused[0], tmp_path / "case", symlinks=True)
    return tmp_path / "case"


def rebuild(case_dir: Path, params=TEST) -> dict:
    m = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
    return build.build(m, case_dir, params=params)


def reg_of(doc: dict, variant: str, jaw: str) -> dict:
    return next(r for r in doc["registrations"] if r["scan_study"] == STUDY[variant] and r["jaw"] == jaw)


def checks(reg: dict) -> dict:
    return {c["check"]: c["state"] for c in reg["checks"]}


def link(doc: dict, link_id: str) -> dict:
    return next(x for x in doc["links"] if x["link_id"] == link_id)


# ------------------------------------------------------------------------------------------------ the run
def test_each_scan_visit_is_fused_once_by_dental_ct_itself(fused):
    case_dir, doc = fused
    st = {s["step"]: s for s in orchestrate.load_state(case_dir)["steps"]}
    for v in VARIANTS:
        s = st[f"{CT}/dental-ct/with-{STUDY[v]}"]
        assert (s["state"], s["reasons"]) == ("done", [])
        assert "--scan" in s["commands"][-1] and "--renumber-from-scan" not in s["commands"][-1]
        assert {g["role"] for g in s["given"]} == {"cbct", "cbct_labels", "cbct_record", "scan_mesh", "scan_document"}
        # only what the fusion adds to the study: the fusion and the planner in the scan's frame
        kinds = sorted(r["kind"] for r in doc["module_results"] if r["path"] in {o["path"] for o in s["outputs"]})
        assert kinds == ["cbct_fusion", "cbct_planner_scan_frame"]
    assert len(doc["registrations"]) == 2 * len(VARIANTS)
    assert case.problems(doc) == [] and build.verify(case_dir) == []


def test_a_second_run_runs_nothing(fused):
    case_dir, doc = fused
    calls = []
    env = orchestrate.default_environment()
    env.runner = lambda argv, cwd, timeout: calls.append(argv) or (1, "")
    again = orchestrate.run(case_dir, CLINICIAN, env)
    assert calls == [] and again == doc


def test_unset_parameters_leave_every_link_short_of_geometric(fused):
    _, doc = fused                       # built with the shipped parameters: none is set
    for reg in doc["registrations"]:
        res = next(c for c in reg["checks"] if c["check"] == "residual")
        assert res["state"] == "not_assessed" and any(c.startswith("param_not_set:") for c in res["codes"])
        assert reg["level"] == "approximate"
    assert all(t["level"] == "approximate" for t in doc["transforms"])
    assert all(x["level"] != "geometric" for x in doc["links"] if x["link_id"].startswith("scan:"))


# ------------------------------------------------------------------------------------------------ section 11
def test_the_right_scan_is_geometric_in_its_lower_jaw_and_waits_in_its_symmetric_upper_jaw(fused):
    """The right case with every test parameter set: what dental-ct can and cannot tell."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    assert case.problems(doc, params=TEST) == []
    lower, upper = reg_of(doc, "right", "lower"), reg_of(doc, "right", "upper")
    assert set(checks(lower).values()) == {"passed"} and lower["level"] == "geometric"
    assert (lower["side"], lower["identity"]) == ("agrees", "consistent")
    assert checks(upper)["mirror_excluded"] == "failed" and upper["side"] == "mirror_not_excluded"
    assert upper["level"] == "approximate"
    low = link(doc, f"scan:{STUDY['right']}:lower")
    assert (low["level"], low["side"], low["path"]) == ("geometric", "agrees", [lower["transform_id"]])
    assert low["placed_as_in"] == {"study_key": CT, "mandible_state": "unknown"}
    assert link(doc, f"scan:{STUDY['right']}:upper")["level"] == "approximate"
    merged = next(o for o in doc["outputs"] if o["output_id"] == "roots_bone_merged_with_crowns")
    assert merged["assessment"] == "not_assessed"      # the mirrored and the other scans' contradictions withhold it
    placed = [t for t in lower["teeth"] if t["state"] == "placed"]
    assert placed and all(t["level"] == "geometric" for t in placed)
    # a tooth is never above its jaw: the upper jaw's placed teeth are approximate
    assert {t["level"] for t in upper["teeth"] if t["state"] == "placed"} == {"approximate"}


def test_a_scan_of_another_anatomy_is_pair_inconsistent_with_a_contradiction_per_tooth(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for jaw, teeth in (("upper", {"14": "cbct", "24": "cbct"}), ("lower", {"34": "scan", "35": "scan"})):
        reg = reg_of(doc, "other", jaw)
        assert reg["identity"] == "pair_inconsistent" and checks(reg)["identity"] == "failed"
        assert reg["level"] == "approximate"
        found = {c["codes"][0].split("=")[1]: c["codes"][1].split("=")[1] for c in doc["contradictions"]
                 if c["topic"] == "tooth_presence" and f"registration={reg['registration_id']}" in c["codes"]}
        assert found == teeth
        for c in doc["contradictions"]:
            if f"registration={reg['registration_id']}" in c["codes"]:
                assert c["withholds"] == "link"
                assert sorted(c["sources"]) == sorted({reg["pairing"]["scan_result"], reg["pairing"]["cbct_result"],
                                                       reg["result_id"]})
                assert any(x.startswith(f"{STUDY['other']}.days_from_anchor=") for x in c["codes"])
                assert any(x.startswith(f"{CT}.days_from_anchor=") for x in c["codes"])


def test_a_mirrored_scan_with_mirrored_numbering_is_never_geometric(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    lower, upper = reg_of(doc, "mirrored", "lower"), reg_of(doc, "mirrored", "upper")
    assert lower["side"] == "laterality_conflict" and lower["identity"] == "pair_inconsistent"
    assert any(c["topic"] == "laterality" and f"registration={lower['registration_id']}" in c["codes"]
               for c in doc["contradictions"])
    assert upper["side"] == "mirror_not_excluded"
    assert lower["level"] == upper["level"] == "approximate"
    # the mirrored numbers the CBCT does not hold are «не суміщено», never drawn
    teeth = {t["fdi"]: t for t in lower["teeth"]}
    for f in (34, 35):
        assert teeth[f]["state"] == "not_registered" and teeth[f]["reasons"] == ["not_in_cbct"]
        assert teeth[f]["level"] == "semantic"


def test_a_scan_document_no_person_reviewed_keeps_its_links_approximate(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for jaw in ("upper", "lower"):
        reg = reg_of(doc, "right_auto", jaw)
        bad = next(c for c in reg["checks"] if c["check"] == "scan_document")
        assert (bad["state"], bad["codes"]) == ("failed", ["status=auto"]) and reg["level"] == "approximate"


def test_a_crown_fit_above_its_bound_keeps_the_edge_approximate_and_is_a_cause(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir, TIGHT)
    reg = reg_of(doc, "right", "lower")
    assert checks(reg)["residual"] == "failed" and reg["level"] == "approximate"
    assert "crown_fit_above_bound" in next(c for c in reg["checks"] if c["check"] == "identity")["codes"]


def test_occlusal_values_stay_not_assessed_and_the_jaws_are_placed_as_in_the_cbct(fused, tmp_path):
    """A CBCT in open-mouth position: nothing occlusal from it; its placement names its mandible state."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    doc["studies"] = [dict(s, mandible_state="open_mouth") if s["study_key"] == CT else s for s in doc["studies"]]
    doc["clinical_input"]["mandible_state"][CT] = {"value": "open_mouth", "declared_by": "clinician"}
    registration.apply(doc, TEST)
    assert link(doc, f"scan:{STUDY['right']}:lower")["placed_as_in"] == {"study_key": CT,
                                                                         "mandible_state": "open_mouth"}
    occ = next(o for o in doc["outputs"] if o["output_id"] == "occlusion_values")
    assert occ["assessment"] == "not_assessed"
    assert all(x["level"] == "semantic" and x["reasons"] == ["occlusion_not_verified"]
               for x in doc["links"] if x["link_id"].startswith("occlusion:"))


def test_the_layers_on_a_day_take_the_latest_dated_study_and_leave_out_the_undated(fused):
    """`layers_on` reads the studies' days (the declarations, step 2): here set on a copy of the document."""
    doc = copy.deepcopy(fused[1])
    for st in doc["studies"]:          # the right visit at day 100, the CBCT at day 0, every other visit undated
        st["days_from_anchor"] = {STUDY["right"]: 100, CT: 0}.get(st["study_key"])
    others = sorted(STUDY[v] for v in VARIANTS if v != "right")
    layers = {x["layer"]: x for x in registration.layers_on(doc, 120, TEST)}
    assert layers["crowns_upper"]["study_key"] == STUDY["right"] and layers["crowns_upper"]["age_days"] == 20
    assert layers["crowns_upper"]["age_check"] == "passed" and layers["crowns_upper"]["undated"] == others
    assert layers["cbct"]["age_days"] == 120 and layers["cbct"]["age_check"] == "failed"     # older than the test bound
    unset = {x["layer"]: x for x in registration.layers_on(doc, 120, P.load())}
    assert unset["cbct"]["age_check"] == "not_assessed" and unset["cbct"]["codes"] == ["param_not_set:max_layer_age_days"]
    early = {x["layer"]: x for x in registration.layers_on(doc, 50, TEST)}
    # on day 50 no visit is dated on or before it: the undated ones are not taken in its place
    assert early["crowns_upper"]["study_key"] is None and early["crowns_upper"]["undated"] == others
    assert early["cbct"]["study_key"] == CT


def test_a_study_whose_date_a_contradiction_withholds_takes_no_part_in_the_choice(fused):
    _, doc = fused
    d = copy.deepcopy(doc)
    seg = next(r for r in d["module_results"] if r["study_key"] == STUDY["right"])
    d["contradictions"].append({"contradiction_id": "c99", "topic": "date", "sources": [seg["result_id"]],
                                "codes": [], "withholds": "date", "resolved": False})
    layers = {x["layer"]: x for x in registration.layers_on(d, 10, TEST)}
    assert STUDY["right"] in layers["crowns_upper"]["undated"]


def test_a_cbct_whose_side_dental_ct_does_not_confirm_arbitrates_nothing(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for r in doc["module_results"]:
        if r["kind"] == "cbct_analysis":
            r["laterality"] = dict(r["laterality"], side_confirmed=False)
    registration.apply(doc, TEST)
    assert {r["side"] for r in doc["registrations"]} == {"laterality_conflict", "laterality_not_cross_checked"}
    patient = next(f for f in doc["frames"] if f["frame_id"] == "patient")
    assert (patient["state"], patient["defined_by"]) == ("not_defined", [])
    assert link(doc, f"study:{CT}")["side"] == "not_confirmed"
    assert all(x["level"] == "semantic" for x in doc["links"])


def test_side_evidence_does_not_go_round_in_a_chain(fused):
    """A scan that agrees with a CBCT whose side its module confirms does not confirm another CBCT: the second pair
    is not cross-checked, the second CBCT stays unconfirmed, and the patient frame is the first CBCT's."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    second = "cbct-b"
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    fus = next(r for r in doc["module_results"] if r["result_id"] == reg_of(doc, "right", "lower")["result_id"])
    new_ana = dict(copy.deepcopy(ana), result_id="dental-ct:91", study_key=second,
                   laterality=dict(ana["laterality"], side_confirmed=False))
    new_fus = dict(copy.deepcopy(fus), result_id="dental-ct:92", study_key=second)
    doc["module_results"] += [new_ana, new_fus]
    doc["studies"].append(dict(next(s for s in doc["studies"] if s["study_key"] == CT), study_key=second,
                               result_ids=["dental-ct:91", "dental-ct:92"]))
    reg = copy.deepcopy(reg_of(doc, "right", "lower"))
    reg.update(registration_id="dental-ct:92:lower", result_id="dental-ct:92", cbct_study=second,
               transform_id="t-dental-ct:92:lower", pairing=dict(reg["pairing"], cbct_result="dental-ct:91",
                                                                  scan_frame_result=None, lps_planner_result=None))
    doc["registrations"].append(reg)
    edge = dict(copy.deepcopy(next(t for t in doc["transforms"]
                                   if t["transform_id"] == reg_of(doc, "right", "lower")["transform_id"])),
                transform_id="t-dental-ct:92:lower", to=f"study:{second}", registration_id="dental-ct:92:lower",
                source={"result_id": "dental-ct:92", "pointer": "/lower/transform_scan_to_cbct"})
    doc["transforms"].append(edge)
    assert registration.structure_problems(doc) == []
    d = registration.derive(doc, TEST)
    by = {r["registration_id"]: x for r, x in zip(doc["registrations"], d["registrations"])}
    assert by[reg_of(doc, "right", "lower")["registration_id"]]["side"] == "agrees"
    assert by["dental-ct:92:lower"]["side"] == "laterality_not_cross_checked"
    links = {x["link_id"]: x for x in d["links"]}
    assert links[f"study:{second}"]["side"] == "not_confirmed" and links[f"study:{second}"]["level"] == "semantic"
    assert registration.patient_frame(doc) == ("defined", [f"study:{CT}"])


def test_a_cycle_above_its_closure_bound_is_never_geometric(fused):
    """Two edges of one pair (pure geometry): the second turned by a tenth of a degree."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = copy.deepcopy(reg_of(doc, "right", "lower"))
    edge = copy.deepcopy(next(t for t in doc["transforms"] if t["registration_id"] == reg["registration_id"]))
    a = math.radians(0.1)
    turn = ((math.cos(a), -math.sin(a), 0.0, 0.0), (math.sin(a), math.cos(a), 0.0, 0.0), (0.0, 0.0, 1.0, 0.0),
            (0.0, 0.0, 0.0, 1.0))
    edge.update(transform_id="t-dental-ct:93:lower", registration_id="dental-ct:93:lower",
                matrix=[list(r) for r in FR.compose(turn, edge["matrix"])])
    reg.update(registration_id="dental-ct:93:lower", transform_id="t-dental-ct:93:lower")
    doc["registrations"].append(reg)
    doc["transforms"].append(edge)
    d = registration.derive(doc, TEST)
    assert len(d["cycles"]) == 1 and d["cycles"][0]["state"] == "failed"
    assert set(d["cycles"][0]["transforms"]) == {edge["transform_id"], reg_of(doc, "right", "lower")["transform_id"]}
    assert {d["transform_levels"][t] for t in d["cycles"][0]["transforms"]} == {"approximate"}
    loose = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=1.0, cycle_closure_mm=1000)
    d = registration.derive(doc, loose)
    assert d["cycles"][0]["state"] == "passed"
    unset = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=1.0)
    d = registration.derive(doc, unset)
    assert d["cycles"][0]["state"] == "not_assessed" and set(d["transform_levels"].values()) == {"approximate"}


# ------------------------------------------------------------------------------------------------ the arithmetic
def test_the_platforms_arithmetic_reproduces_dental_cts_own_numbers(fused):
    _, doc = fused
    for reg in doc["registrations"]:
        ar = reg["module_values"]["arithmetic"]
        assert ar["problems"] == [] and ar["teeth_checked"] > 0
        assert ar["worst_point_mm"] <= FR.POINT_TOL_MM and ar["worst_round_trip_rotation"] <= FR.TOL
        assert ar["worst_round_trip_translation_mm"] <= FR.POINT_TOL_MM


def test_dental_cts_own_error_at_the_phantoms_known_transform_is_measured(fused, scans):
    """The gate reports it (docs/gates/phase-2.md): the registered transform composed with the true one, at the CBCT
    teeth's crown centres - a number of the module, measured, not bounded here."""
    _, doc = fused
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    centres = [tuple(p) for p in ana["observations"]["tooth_centroids"].values()]
    for v in ("right", "right_auto", "other"):
        T = made["variants"][v]["true_transform_cbct_to_scan"]
        for jaw in ("upper", "lower"):
            M = next(t for t in doc["transforms"] if t["registration_id"] == reg_of(doc, v, jaw)["registration_id"])
            E = FR.compose(M["matrix"], [list(r) for r in T])          # scan -> CBCT after CBCT -> scan: identity
            err = max(math.dist(FR.apply(E, p), p) for p in centres)
            assert math.isfinite(err) and math.isfinite(FR.rotation_deg(E))


# ------------------------------------------------------------------------------------------------ derived, never input
def test_a_level_check_or_outcome_written_into_the_document_is_refused(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for edit in (lambda d: d["registrations"][0].update(level="geometric"),
                 lambda d: d["registrations"][0]["checks"][0].update(state="passed" if
                                                                    d["registrations"][0]["checks"][0]["state"] != "passed"
                                                                    else "failed"),
                 lambda d: d["registrations"][0].update(side="agrees" if d["registrations"][0]["side"] != "agrees"
                                                        else "mirror_not_excluded"),
                 lambda d: d["transforms"][0].update(level="geometric" if d["transforms"][0]["level"] != "geometric"
                                                     else "approximate"),
                 lambda d: d["links"][0].update(level="semantic" if d["links"][0]["level"] != "semantic"
                                                else "geometric"),
                 lambda d: d["tooth_map"].pop(),
                 lambda d: d["frames"].pop()):
        d = copy.deepcopy(doc)
        edit(d)
        assert case.problems(d, params=TEST) != []


def test_each_condition_of_the_geometric_level_lowers_it_when_it_does_not_hold(fused):
    """Removing any check's pass lowers the level, never raises it (docs/phase2.md, section 4)."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    rid = reg_of(doc, "right", "lower")["registration_id"]
    seg_id = reg_of(doc, "right", "lower")["pairing"]["scan_result"]
    ct_id = reg_of(doc, "right", "lower")["pairing"]["cbct_result"]

    def mv(**kw):
        return lambda d: next(r for r in d["registrations"] if r["registration_id"] == rid)["module_values"].update(kw)

    def res(rid_, **kw):
        return lambda d: next(r for r in d["module_results"] if r["result_id"] == rid_).update(kw)

    edits = {
        "common_teeth": mv(common_teeth=[31, 32]),
        "scan_document": mv(document={"sha256": "0" * 64, "status": "auto"}),
        "scan_hashes": mv(given_scan_meshes_sha256=["0" * 64]),
        "scan_hashes_not_run": mv(given_scan_meshes_sha256=[], given_scan_documents_sha256=[]),
        "mirror_excluded": mv(handedness="undetermined"),
        "mirror_flag": mv(dental_seg_flag=True),
        "cbct_side": lambda d: next(r for r in d["module_results"] if r["result_id"] == ct_id).update(
            laterality={"source_status": [], "side_confirmed": False}),
        "residual": mv(crown_fit_median_mm=9.0),
        "identity": mv(scan_teeth=[11]),
        "arithmetic": mv(arithmetic=None),
        "orientation": lambda d: next(r for r in d["module_results"] if r["result_id"] == seg_id)["observations"]
        .update(orientation_settled=False),
        "seg_mirror_flag": lambda d: next(r for r in d["module_results"] if r["result_id"] == seg_id)["observations"]
        .update(mirror_flags=["possibly_mirrored"]),
        "deferred": res(seg_id, whole_result_blocked=True),
    }
    assert reg_of(doc, "right", "lower")["level"] == "geometric"
    for name, edit in edits.items():
        d = copy.deepcopy(doc)
        edit(d)
        derived = registration.derive(d, TEST)
        level = {r["registration_id"]: x["level"] for r, x in zip(d["registrations"], derived["registrations"])}[rid]
        assert level == "approximate", name


def test_a_below_plane_tooth_of_the_cbct_is_not_missing_from_the_scan(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    assert 38 in reg["module_values"]["cbct_teeth"] and 38 not in reg["module_values"]["scan_teeth"]
    assert reg["identity"] == "consistent"
    d = copy.deepcopy(doc)
    for r in d["module_results"]:
        if r["kind"] == "cbct_analysis":
            r["observations"]["teeth_below_plane"] = []
    assert "cbct_tooth_not_in_scan:38" in registration.identity_causes(d, reg_of(d, "right", "lower"))


def test_the_tooth_map_lists_every_tooth_by_who_holds_it(fused):
    _, doc = fused
    tm = {t["fdi"]: t for t in doc["tooth_map"]}
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    assert ana["result_id"] in tm[38]["held_by"] and ana["result_id"] in tm[44]["held_by"]
    assert ana["result_id"] not in tm[34]["held_by"]          # the case's CBCT lacks 34: only the other scans hold it
    assert all(x["state"] in ("placed", "not_registered") for t in tm.values() for x in t["registrations"])


def test_the_frames_of_the_case_and_its_patient_frame(fused):
    _, doc = fused
    ids = {f["frame_id"]: f for f in doc["frames"]}
    assert ids["patient"]["state"] == "defined" and ids["patient"]["defined_by"] == [f"study:{CT}"]
    assert ids[f"study:{CT}"]["convention"] == "lps"
    for v in VARIANTS:
        for jaw in ("upper", "lower"):
            assert ids[f"scan:{STUDY[v]}:{jaw}"]["state"] == "defined"
            assert ids[f"canonical:{STUDY[v]}:{jaw}"]["convention"] == f"seg_canonical_{jaw}"
    assert ids[f"occlusal_plane:{CT}:upper"]["system"] == "occlusal_plane"
    assert ids["frankfort_horizontal"]["state"] == ids["natural_head_position"]["state"] == "not_available"
    for t in doc["transforms"]:
        assert t["from"] in ids and t["to"] in ids and FR.is_rigid(t["matrix"])
        assert t["body"] == ("cranium" if t["from"].endswith(":upper") else "mandible")


# ------------------------------------------------------------------------------------------------ the fusion step
def test_without_a_dental_seg_document_the_fusion_waits(fused, scans, tmp_path):
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    case_dir = copy_of(fused, tmp_path)
    inbox = tmp_path / "more"
    sid = made["variants"]["right"]["scan_ids"]["upper"]
    raw = (scans / "scans/right" / f"{sid}.ply").read_bytes()
    raw = raw + b"\n"                                  # another file: the same mesh would be a duplicate
    (inbox / "u.ply").parent.mkdir(parents=True)
    (inbox / "u.ply").write_bytes(raw)
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": {
        hashlib.sha256(raw).hexdigest(): {"role": "intraoral_scan_upper", "study": "scan-v"}}}, CLINICIAN)
    declare.declare(case_dir, CLINICIAN, dentition_stage={"scan-v": "permanent"}, age_at_study={"scan-v": (29, "years")})
    orchestrate.run(case_dir, CLINICIAN)
    st = {s["step"]: s for s in orchestrate.load_state(case_dir)["steps"]}
    s = st[f"{CT}/dental-ct/with-scan-v"]
    assert (s["state"], s["reasons"]) == ("blocked", ["dependency_not_done"])
    assert s["codes"] == ["scan_document.upper=0", "step=scan-v/dental-seg:blocked"]


def _more_documents(scans: Path, case_dir: Path, *statuses: str) -> None:
    """Bring the right visit's other documents of the same meshes into its study (a second intake batch)."""
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    inbox = case_dir.parent / ("more-" + "-".join(statuses))
    answers = {}
    for jaw, sid in made["variants"]["right"]["scan_ids"].items():
        for st in statuses:
            raw = (scans / "scans/right" / f"{sid}.{st}.json").read_bytes()
            (inbox / f"{jaw}-{st}.json").parent.mkdir(parents=True, exist_ok=True)
            (inbox / f"{jaw}-{st}.json").write_bytes(raw)
            answers[hashlib.sha256(raw).hexdigest()] = {"study": STUDY["right"]}
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": answers}, CLINICIAN)


def _right_step(case_dir: Path) -> dict:
    return next(s for s in orchestrate.load_state(case_dir)["steps"] if s["partner"] == STUDY["right"])


def test_a_document_a_person_labelled_is_taken_before_the_modules_own(fused, scans, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    labelled = set(_right_step(case_dir)["given"][i]["sha256"] for i, g in enumerate(_right_step(case_dir)["given"])
                   if g["role"] == "scan_document")
    _more_documents(scans, case_dir, "auto")
    first = [s for s in orchestrate.load_state(case_dir)["steps"] if not s["partner"]]
    planned = next(s for s in orchestrate.plan_fusions(case_dir, first) if s["partner"] == STUDY["right"])
    assert {g["sha256"] for g in planned["given"] if g["role"] == "scan_document"} == labelled
    calls = []
    env = orchestrate.default_environment()
    env.runner = lambda argv, cwd, timeout: calls.append(argv) or (1, "")
    orchestrate.run(case_dir, CLINICIAN, env)
    assert calls == [] and _right_step(case_dir)["state"] == "done"      # the same documents: nothing runs again


def test_two_documents_a_person_made_of_one_mesh_are_ambiguous(fused, scans, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    kept = _right_step(case_dir)["outputs"]
    _more_documents(scans, case_dir, "reviewed")
    orchestrate.run(case_dir, CLINICIAN)
    step = _right_step(case_dir)
    assert (step["state"], step["reasons"]) == ("blocked", ["inputs_ambiguous"])
    assert step["codes"] == ["scan_document.lower=2", "scan_document.upper=2"]
    assert not any((case_dir / o["path"]).exists() for o in kept)       # its earlier results left the case
    doc = build.case.load(case_dir / "case.json")
    assert not any(r["scan_study"] == STUDY["right"] for r in doc["registrations"])


def test_the_fusion_waits_for_the_studys_own_analysis(fused):
    case_dir, _ = fused
    first = [dict(s, state="failed") if s["step"] == f"{CT}/dental-ct" else s
             for s in orchestrate.load_state(case_dir)["steps"] if not s["partner"]]
    planned = orchestrate.plan_fusions(case_dir, first)
    assert len(planned) == len(VARIANTS)
    for s in planned:
        assert (s["state"], s["reasons"], s["codes"]) == ("blocked", ["dependency_not_done"],
                                                         [f"step={CT}/dental-ct:failed"])
        assert s["commands"] == [] and s["stage"] == {}


def test_the_guard_lets_the_scan_through_but_never_a_renumbering(tmp_path):
    step = {"module": "dental-ct", "study_key": "s", "partner": "scan-1"}
    record = tmp_path / "runs/s/dental-ct-with-scan-1/in" / f"{orchestrate.CT_STEM}_phantom.json"
    record.parent.mkdir(parents=True)
    record.write_bytes(b"{}")
    good = orchestrate.ct_command("analyze", "--image", "v", "--labels", "l", "--study-id", "phantom:s", "--scan",
                                  "x", "--out", "o")
    orchestrate._guard(good, step, tmp_path)
    for bad in (good + ["--renumber-from-scan"], good + ["--confirm-renumbering", "16:17"]):
        with pytest.raises(orchestrate.RunError):
            orchestrate._guard(bad, step, tmp_path)


def test_a_fusion_run_whose_analysis_is_not_the_studys_is_not_taken(fused, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    steps = orchestrate.load_state(case_dir)["steps"]
    fusion = next(s for s in steps if s["partner"] == STUDY["right"])
    plain = next(s for s in steps if s["step"] == f"{CT}/dental-ct")
    assert fusion["state"] == "done"
    other = dict(copy.deepcopy(plain), outputs=[dict(o, sha256="0" * 64) for o in plain["outputs"]])
    judged = copy.deepcopy(fusion)
    orchestrate._judge(case_dir, judged, [other])
    assert (judged["state"], judged["reasons"], judged["outputs"]) == ("failed", ["run_differs_from_study"], [])
    assert not (case_dir / "runs" / CT / f"dental-ct-with-{STUDY['right']}").exists()
    same = copy.deepcopy(fusion)
    orchestrate._judge(copy_of(fused, tmp_path / "again"), same, [plain])
    assert same["state"] == "done"


def test_a_scan_frame_point_off_by_more_than_the_rounding_fails_the_arithmetic(fused, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    sf = next(r for r in doc["module_results"] if r["result_id"] == reg["pairing"]["scan_frame_result"])
    data = json.loads((case_dir / sf["path"]).read_text(encoding="utf-8"))
    tooth = next(k for k in data["teeth"] if int(k) // 10 in (3, 4))
    data["teeth"][tooth]["crown_tip"][0] += 0.05                       # five times the module's own rounding
    (case_dir / sf["path"]).write_text(json.dumps(data), encoding="utf-8")
    again = rebuild(case_dir)
    bad = reg_of(again, "right", "lower")
    assert "points" in bad["module_values"]["arithmetic"]["problems"]
    assert checks(bad)["arithmetic"] == "failed" and bad["level"] == "approximate"


# ------------------------------------------------------------------------------------------------ the page
def test_the_page_shows_the_registrations_links_tooth_map_and_layers_in_glossary_words(fused):
    case_dir, doc = fused
    uk = page.render(doc, lang="uk", actor=CLINICIAN, case_dir=case_dir)
    for words in ("Системи координат", "Суміщення сканів із КПКТ", "Зв'язок даних з аватаром",
                  "Відповідність зубів між модальностями", "Шари на обрану дату", "наближено — не для вимірів",
                  "дзеркальну копію не виключено", "суперечність боку", "не суміщено", "оклюзію не перевірено",
                  "пара неузгоджена", "не оцінено", "щелепи стоять, як у дослідженні"):
        assert html_text(uk).count(words) >= 1, words
    geo = rebuild(case_dir)
    en = page.render(geo, lang="en", actor=CLINICIAN, day=0, params=TEST)
    assert "limits not validated" in en and "geometric" in en
    assert "http" not in en.replace("http-equiv", "")


def html_text(h: str) -> str:
    import html as H
    return H.unescape(h)


# ------------------------------------------------------------------------------------------------ more planted faults
def test_a_fusion_the_platform_did_not_run_and_without_a_scan_document_is_never_geometric(tmp_path):
    """dental-ct's own phantom crowns fused with no dental-seg document (the module fixture) brought by the intake:
    no document, no hash of the platform's, no scan in the case to place."""
    doc = synthetic.make_case(tmp_path, ("intraoral_scan", "cbct"))
    regs = {r["jaw"]: r for r in doc["registrations"]}
    for r in regs.values():
        c = {x["check"]: x for x in r["checks"]}
        assert (c["scan_document"]["state"], c["scan_document"]["codes"]) == ("failed", ["no_document"])
        assert (c["scan_hashes"]["state"], c["scan_hashes"]["codes"]) == ("not_assessed", ["not_run_by_platform"])
        assert r["scan_study"] is None and r["transform_id"] is None and r["level"] == "approximate"
    assert doc["transforms"] == []
    assert all(x["level"] == "semantic" and x["reasons"] == ["no_registration"]
               for x in doc["links"] if x["link_id"].startswith("scan:"))


def test_a_cbcts_age_contradiction_withholds_its_fusion_with_its_analysis(tmp_path):
    """A child declared below dental-ct's adult age: dental-ct's rule 3.6 withholds every numbered file of the study,
    the fusion as its analysis."""
    doc = synthetic.make_case(tmp_path, ("intraoral_scan", "cbct"), clinical="child")
    fusion = next(r for r in doc["module_results"] if r["kind"] == "cbct_fusion")["result_id"]
    assert any(c["topic"] == "age" and fusion in c["sources"] for c in doc["contradictions"])
    merged = next(o for o in doc["outputs"] if o["output_id"] == "roots_bone_merged_with_crowns")
    assert merged["reason"] == "contradiction_unresolved"


def test_the_structure_of_a_registration_is_held_by_the_parser(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for edit in (lambda d: d["transforms"][0].update(body="cranium" if d["transforms"][0]["body"] == "mandible"
                                                     else "mandible"),
                 lambda d: d["transforms"][0].update(to="study:cbct-z"),
                 lambda d: d["transforms"][0]["matrix"][0].__setitem__(0, -d["transforms"][0]["matrix"][0][0]),
                 lambda d: d["registrations"][0].update(result_id=d["registrations"][0]["pairing"]["cbct_result"]),
                 lambda d: d["registrations"][0]["pairing"].update(scan_result=d["registrations"][0]["result_id"]),
                 lambda d: d["registrations"].append(copy.deepcopy(d["registrations"][0]))):
        d = copy.deepcopy(doc)
        edit(d)
        assert case.problems(d, params=TEST) != []


def test_a_document_built_with_other_parameters_is_stale_not_wrong(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)                   # the test parameters
    assert case.stale(doc) == ["params.yaml"] and case.problems(doc) == []
    assert case.stale(doc, TEST) == [] and case.problems(doc, params=TEST) == []


def test_a_document_of_another_mesh_never_reaches_the_fusion(fused, scans, tmp_path):
    """The other visit's upper document answered into the right visit: it labels another mesh, so the right visit's
    fusion keeps its own documents and nothing runs again."""
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    case_dir = copy_of(fused, tmp_path)
    before = _right_step(case_dir)["given"]
    sid = made["variants"]["other"]["scan_ids"]["upper"]
    raw = (scans / "scans/other" / f"{sid}.json").read_bytes()
    raw = json.dumps(dict(json.loads(raw), scan_id=made["variants"]["right"]["scan_ids"]["upper"])).encode()
    (tmp_path / "in2").mkdir()
    (tmp_path / "in2" / "u.json").write_bytes(raw)
    intake.intake(tmp_path / "in2", case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": {
        hashlib.sha256(raw).hexdigest(): {"study": STUDY["right"]}}}, CLINICIAN)
    calls = []
    env = orchestrate.default_environment()
    env.runner = lambda argv, cwd, timeout: calls.append(argv) or (1, "")
    orchestrate.run(case_dir, CLINICIAN, env)
    assert calls == [] and _right_step(case_dir)["state"] == "done" and _right_step(case_dir)["given"] == before


def test_a_welded_document_blocks_its_visit(fused, tmp_path):
    """An STL's document numbers its welded vertices, which dental-ct does not read (Д-2): the visit waits."""
    case_dir = copy_of(fused, tmp_path)
    rep = json.loads((case_dir / "intake_report.json").read_text(encoding="utf-8"))
    entry = next(e for e in rep["files"] if e.get("module") == "dental-seg" and e.get("study_key") == STUDY["right"])
    doc = json.loads((case_dir / entry["path"]).read_text(encoding="utf-8"))
    doc["mesh"]["welded"] = True
    raw = json.dumps(doc).encode()
    (case_dir / entry["path"]).write_bytes(raw)
    entry["sha256"] = hashlib.sha256(raw).hexdigest()         # as if the intake had taken this document
    (case_dir / "intake_report.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    first = [s for s in orchestrate.load_state(case_dir)["steps"] if not s["partner"]]
    planned = next(s for s in orchestrate.plan_fusions(case_dir, first) if s["partner"] == STUDY["right"])
    jaw = doc["jaw"]
    assert (planned["state"], planned["reasons"]) == ("blocked", ["not_implemented_in_this_version"])
    assert f"scan_mesh_welded.{jaw}=true" in planned["codes"]
