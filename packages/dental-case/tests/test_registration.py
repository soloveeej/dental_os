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

from dentalcase import (adapters, build, capabilities, case, declare, frames as FR, intake, manifest, orchestrate,
                        page, params as P, registration, roles, synthetic)

from conftest import PACKAGE

CLINICIAN = roles.Actor("clinician", "clin-01")
VARIANTS = ("right", "right_auto", "mirrored", "other", "lower_only")      # the scan visits of the main case
GERM = "germ_right"                                                       # the scan visit of the germ case
FOV = ("right", "moved")                                    # the scan visits of the field-of-view case
STUDY = {v: "scan-" + v.replace("_", "-") for v in VARIANTS + (GERM, "moved")}
CT, CT_GERM, CT_FOV = "cbct-a", "cbct-g", "cbct-f"
# test values only (docs/phase2.md): a bound the right scan's fit is within, and one it is not
TEST = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=1.0, cycle_closure_mm=0.01,
                         max_layer_age_days=30, scan_cbct_max_gap_days=30)
TIGHT = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.05, scan_cbct_crown_fit_p95_mm=0.1, cycle_closure_mm=0.01,
                          max_layer_age_days=30, scan_cbct_max_gap_days=30)
# and one a jaw with a crown moved 2 mm between its studies is within (dental-ct's p95 of the jaw is its teeth's)
LOOSE = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=3.0, cycle_closure_mm=0.01,
                          max_layer_age_days=30, scan_cbct_max_gap_days=30)


# DENTAL_CASE_PHASE2_CACHE (the deliberate breakages, scripts/breakages_phase2.py): a folder that keeps the made
# scans and the fused case between runs; the case is copied and built again by the code under test, never trusted
CACHE = os.environ.get("DENTAL_CASE_PHASE2_CACHE")


@pytest.fixture(scope="session")
def scans(tmp_path_factory) -> Path:
    script = PACKAGE / "scripts" / "make_phantom_scans.py"
    out = Path(CACHE) / "scans" if CACHE else tmp_path_factory.mktemp("phantom_scans")
    if not (out / "made.json").is_file():
        subprocess.run([sys.executable, str(script), str(out)], check=True, capture_output=True)
    made = json.loads((out / "made.json").read_text(encoding="utf-8"))
    if made.get("script_sha256") != hashlib.sha256(script.read_bytes()).hexdigest():
        pytest.fail(f"{out} was made by another make_phantom_scans.py: give DENTAL_CASE_PHASE2_CACHE a new folder")
    return out


def take_in(scans: Path, root: Path, variants=VARIANTS, ct_files=("vol", "lab", "rec"), days=None,
            cbct=("cbct", "phantom-asym"), ct_key=CT) -> Path:
    """A case of a phantom CBCT and the scan visits, through the intake: each mesh and its dental-seg document
    answered into the visit's study; the declarations for every study."""
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    inbox, case_dir = root / "inbox", root / "case"
    answers = {}

    def put(src: Path, name: str, role, study):
        raw = src.read_bytes()
        (inbox / name).parent.mkdir(parents=True, exist_ok=True)
        (inbox / name).write_bytes(raw)
        answers[hashlib.sha256(raw).hexdigest()] = {k: v for k, v in (("role", role), ("study", study)) if v}

    folder, stem = cbct
    ct = {"vol": (f"{stem}_cbct.nii.gz", "ct/demo_20900101.nii.gz", "cbct"),
          "lab": (f"{stem}_cbct_labels.nii.gz", "ct/demo_labels_20900101.nii.gz", "cbct_labels"),
          "rec": (f"{stem}_cbct_phantom.json", "ct/demo_record.json", "cbct_record")}
    for part in ct_files:
        src, name, role = ct[part]
        put(scans / folder / src, name, role, ct_key)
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


def _run_case(tmp_path_factory, name: str, make) -> tuple[Path, dict]:
    """A case made by `make(root)` and run by the orchestrator with the real modules - or, with the cache, a copy
    of the one made before, built again by the code under test."""
    root = tmp_path_factory.mktemp(name)
    kept = Path(CACHE) / name if CACHE else None
    if kept is not None and (kept / "case").is_dir():
        shutil.copytree(kept / "case", root / "case", symlinks=True)
        case_dir = root / "case"
        return case_dir, manifest.refresh(case_dir)
    case_dir = make(root)
    doc = orchestrate.run(case_dir, CLINICIAN)
    if kept is not None:
        shutil.copytree(case_dir, kept / "case", symlinks=True)
    return case_dir, doc


@pytest.fixture(scope="session")
def fused(scans, tmp_path_factory):
    """One case: the CBCT and the five scan visits, run by the orchestrator with the real dental-ct."""
    return _run_case(tmp_path_factory, "fused", lambda root: take_in(scans, root))


@pytest.fixture(scope="session")
def germ(scans, tmp_path_factory):
    """Another case: the germ CBCT - dental-ct's impacted 38, a successor germ beyond the root of 44 - and the scan
    visit of its anatomy."""
    return _run_case(tmp_path_factory, "germ", lambda root: take_in(
        scans, root, variants=(GERM,), cbct=("cbct-germ", "phantom-germ"), ct_key=CT_GERM))


@pytest.fixture(scope="session")
def fov(scans, tmp_path_factory):
    """A third case: a CBCT whose field of view holds the lower jaw alone, the right visit, and a visit of the lower
    jaw with two crowns moved between the studies (`MOVED` of the script)."""
    return _run_case(tmp_path_factory, "fov", lambda root: take_in(
        scans, root, variants=FOV, cbct=("cbct-fov", "phantom-fov"), ct_key=CT_FOV))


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
    # one registration per jaw of each fusion: the visit of one jaw is a fusion of that jaw (contract 0.3.0)
    for f in (r for r in doc["module_results"] if r["kind"] == "cbct_fusion"):
        assert sorted(r["jaw"] for r in doc["registrations"] if r["result_id"] == f["result_id"]) == \
            f["observations"]["jaws"]
    assert len(doc["registrations"]) == 2 * len(VARIANTS) - 1
    assert [r["jaw"] for r in doc["registrations"] if r["scan_study"] == STUDY["lower_only"]] == ["lower"]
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
    assert (lower["side"], lower["marks"], lower["identity"]) == ("agrees", [], "consistent")
    # the upper arch is symmetric: dental-ct's mirror check cannot tell, so the pair waits for the clinician
    assert checks(upper)["mirror_excluded"] == "failed"
    assert (upper["side"], upper["marks"]) == ("laterality_not_cross_checked", ["mirror_not_excluded"])
    assert upper["level"] == "approximate"
    low = link(doc, f"scan:{STUDY['right']}:lower")
    assert (low["level"], low["side"], low["identity"], low["path"]) == ("geometric", "agrees", "consistent",
                                                                        [lower["transform_id"]])
    assert low["placed_as_in"] == {"study_key": CT, "mandible_state": "unknown"}
    up = link(doc, f"scan:{STUDY['right']}:upper")
    assert (up["level"], up["path"], up["reasons"]) == ("semantic", [], ["awaiting_clinician"])
    merged = next(o for o in doc["outputs"] if o["output_id"] == "roots_bone_merged_with_crowns")
    assert merged["assessment"] == "not_assessed"      # the mirrored and the other scans' contradictions withhold it
    # a tooth is never above its jaw, and one dental-ct limits or finds moved never above approximate
    placed = [t for t in lower["teeth"] if t["state"] == "placed"]
    assert placed and {t["level"] for t in placed if not t["marks"]} == {"geometric"}
    marked = [t for t in placed if t["marks"]]
    assert marked and {t["level"] for t in marked} == {"approximate"}
    for t in lower["teeth"]:
        assert ("moved" in t["marks"]) == ("moved" in t["flags"])
        assert ("limited_by_module" in t["marks"]) == bool(t["limited"])
    assert {t["level"] for t in upper["teeth"] if t["state"] == "placed"} == {"approximate"}
    assert all("handedness_undetermined" in t["limited"] for t in upper["teeth"])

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
    assert (upper["side"], upper["marks"]) == ("laterality_not_cross_checked", ["mirror_not_excluded"])
    assert lower["level"] == upper["level"] == "approximate"
    # the mirrored numbers the CBCT does not hold are «не суміщено», never drawn
    teeth = {t["fdi"]: t for t in lower["teeth"]}
    for f in (34, 35, 48):
        assert teeth[f]["state"] == "not_registered" and teeth[f]["reasons"] == ["not_in_cbct"]
        assert teeth[f]["level"] == "semantic"
    # neither jaw of the visit is merged: the side contradiction of one stops both (one record, one visit)
    low, up = link(doc, f"scan:{STUDY['mirrored']}:lower"), link(doc, f"scan:{STUDY['mirrored']}:upper")
    assert (low["level"], low["path"], low["side"]) == ("semantic", [], "laterality_conflict")
    assert {"laterality_conflict", "pair_inconsistent", "contradiction_unresolved"} <= set(low["reasons"])
    assert (up["level"], up["path"]) == ("semantic", []) and "contradiction_unresolved" in up["reasons"]

def test_a_scan_document_no_person_reviewed_keeps_its_links_approximate(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for jaw in ("upper", "lower"):
        reg = reg_of(doc, "right_auto", jaw)
        bad = next(c for c in reg["checks"] if c["check"] == "scan_document")
        assert (bad["state"], bad["codes"]) == ("failed", ["status=auto"]) and reg["level"] == "approximate"
    low = link(doc, f"scan:{STUDY['right_auto']}:lower")
    assert (low["level"], low["path"]) == ("approximate", [reg_of(doc, "right_auto", "lower")["transform_id"]])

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
    others = sorted(STUDY[v] for v in VARIANTS if v not in ("right", "lower_only"))    # the visits with an upper jaw
    layers = {x["layer"]: x for x in registration.layers_on(doc, 120, TEST)}
    assert layers["crowns_upper"]["study_key"] == STUDY["right"] and layers["crowns_upper"]["age_days"] == 20
    assert layers["crowns_upper"]["age_check"] == "passed" and layers["crowns_upper"]["undated"] == others
    assert layers["cbct"]["age_days"] == 120 and layers["cbct"]["age_check"] == "failed"     # older than the test bound
    unset = {x["layer"]: x for x in registration.layers_on(doc, 120, P.load())}
    assert unset["cbct"]["age_check"] == "not_assessed" and unset["cbct"]["codes"] == ["param_not_set:max_layer_age_days"]
    early = {x["layer"]: x for x in registration.layers_on(doc, 50, TEST)}
    # on day 50 no visit is dated on or before it: the undated ones are not taken in its place (nor tied at a day)
    assert early["crowns_upper"]["study_key"] is None and early["crowns_upper"]["undated"] == others
    assert (early["crowns_upper"]["codes"], early["crowns_upper"]["tied"]) == (["no_dated_study_on_or_before_the_day"], [])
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
    new_fus["observations"] = dict(new_fus["observations"], jaws=["lower"])     # one jaw of it is registered here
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
    # the registrations of the open cycle and their teeth fall with their transforms (never above them)
    by = {r["registration_id"]: x for r, x in zip(doc["registrations"], d["registrations"])}
    for rid in (reg["registration_id"], reg_of(doc, "right", "lower")["registration_id"]):
        assert by[rid]["level"] == "approximate"
        assert {t["level"] for t in by[rid]["teeth"] if t["state"] == "placed"} == {"approximate"}
    loose = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=1.0, cycle_closure_mm=1000,
                              scan_cbct_max_gap_days=30)
    d = registration.derive(doc, loose)
    assert d["cycles"][0]["state"] == "passed"
    unset = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=1.0, scan_cbct_max_gap_days=30)
    d = registration.derive(doc, unset)
    assert d["cycles"][0]["state"] == "not_assessed"
    assert {d["transform_levels"][t] for t in d["cycles"][0]["transforms"]} == {"approximate"}


# ------------------------------------------------------------------------------------------------ the arithmetic
def test_the_platforms_arithmetic_reproduces_dental_cts_own_numbers(fused):
    _, doc = fused
    for reg in doc["registrations"]:
        ar = reg["module_values"]["arithmetic"]
        assert ar["problems"] == [] and ar["teeth_checked"]
        assert ar["worst_point_mm"] <= FR.POINT_TOL_MM and ar["worst_round_trip_rotation"] <= FR.TOL
        assert ar["worst_round_trip_translation_mm"] <= FR.POINT_TOL_MM
        # every tooth that would be placed is one the arithmetic checked
        placeable = [t["fdi"] for t in reg["teeth"] if not t["reasons"]]
        assert set(placeable) <= set(ar["teeth_checked"])

def test_dental_cts_own_error_at_the_phantoms_known_transform_is_measured(fused, scans):
    """The gate reports it (docs/gates/phase-2.md): the registered transform composed with the true one, at the CBCT
    teeth's crown centres - a number of the module, measured, not bounded here."""
    _, doc = fused
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    centres = [tuple(p) for p in ana["observations"]["tooth_centroids"].values()]
    for v in ("right", "right_auto", "other", "lower_only"):
        T = made["variants"][v]["true_transform_cbct_to_scan"]
        for jaw in made["variants"][v]["scan_ids"]:
            M = next(t for t in doc["transforms"] if t["registration_id"] == reg_of(doc, v, jaw)["registration_id"])
            E = FR.compose(M["matrix"], [list(r) for r in T])          # scan -> CBCT after CBCT -> scan: identity
            err = max(math.dist(FR.apply(E, p), p) for p in centres)
            assert math.isfinite(err) and math.isfinite(FR.rotation_deg(E))

# ------------------------------------------------------------------------------------------------ derived, never input
def test_a_level_check_or_outcome_written_into_the_document_is_refused(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for edit in (lambda d: d["registrations"][0].update(level="geometric" if d["registrations"][0]["level"] != "geometric"
                                                        else "approximate"),
                 lambda d: d["registrations"][0]["checks"][0].update(state="passed" if
                                                                    d["registrations"][0]["checks"][0]["state"] != "passed"
                                                                    else "failed"),
                 lambda d: d["registrations"][0].update(side="agrees" if d["registrations"][0]["side"] != "agrees"
                                                        else "laterality_not_cross_checked"),
                 lambda d: d["registrations"][0].update(marks=[] if d["registrations"][0]["marks"]
                                                        else ["mirror_not_excluded"]),
                 lambda d: d["registrations"][0]["teeth"][0].update(level="geometric" if
                                                                   d["registrations"][0]["teeth"][0]["level"] != "geometric"
                                                                   else "approximate"),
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
        "units": lambda d: next(r for r in d["module_results"] if r["result_id"] == seg_id)["observations"]
        .update(units_mm=False),
        "unknown_warning": mv(scan_warnings=["unknown_warning"]),
        "orientation_warning": mv(scan_warnings=["orientation_uncertain"]),
        "seg_mirror_warning": mv(seg_possibly_mirrored=True),
        "possibly_mirrored": mv(possibly_mirrored=True),
        "documents_given": mv(given_scan_documents_sha256=["0" * 64]),
        "mirror_flags_unread": lambda d: next(r for r in d["module_results"] if r["result_id"] == seg_id)
        ["observations"].pop("mirror_flags"),
        "analysis_withheld": res(ct_id, whole_result_blocked=True),
        "below_plane_unread": lambda d: next(r for r in d["module_results"] if r["result_id"] == ct_id)
        ["observations"].pop("teeth_below_plane"),
        "undated": lambda d: next(s for s in d["studies"] if s["study_key"] == STUDY["right"])
        .update(days_from_anchor=None),
        "gap": lambda d: next(s for s in d["studies"] if s["study_key"] == STUDY["right"]).update(days_from_anchor=31),
    }
    assert reg_of(doc, "right", "lower")["level"] == "geometric"
    for name, edit in edits.items():
        d = copy.deepcopy(doc)
        edit(d)
        derived = registration.derive(d, TEST)
        level = {r["registration_id"]: x["level"] for r, x in zip(d["registrations"], derived["registrations"])}[rid]
        assert level == "approximate", name


def test_a_below_plane_tooth_of_the_cbct_is_no_cause_and_no_consistency(germ):
    """dental-ct's impacted 38 is below the occlusal plane and the scan holds no crown of it. Below its pending depth
    an erupted tooth would read the same, so its absence from the scan is neither a contradiction nor a pass: the
    identity waits for the clinician and the jaw is not merged."""
    case_dir, _ = germ
    doc = rebuild(case_dir)
    reg = reg_of(doc, GERM, "lower")
    assert 38 in reg["module_values"]["cbct_teeth"] and 38 not in reg["module_values"]["scan_teeth"]
    ident = next(c for c in reg["checks"] if c["check"] == "identity")
    assert (ident["state"], ident["codes"]) == ("not_assessed", ["cbct_tooth_below_plane_not_in_scan:38"])
    assert reg["identity"] == "not_assessed" and reg["level"] == "approximate"
    assert not any(f"registration={reg['registration_id']}" in c["codes"] for c in doc["contradictions"])
    low = link(doc, f"scan:{STUDY[GERM]}:lower")
    assert (low["level"], low["path"], low["reasons"]) == ("semantic", [], ["awaiting_clinician"])
    d = copy.deepcopy(doc)
    for r in d["module_results"]:
        if r["kind"] == "cbct_analysis":
            r["observations"]["teeth_below_plane"] = []
    causes, _ = registration.identity(d, reg_of(d, GERM, "lower"))
    assert "cbct_tooth_not_in_scan:38" in causes
    for name in ("teeth_below_plane", "numbering_withheld", "missing_not_assessed"):   # needed, missing: no pass
        d = copy.deepcopy(doc)
        next(r for r in d["module_results"] if r["kind"] == "cbct_analysis")["observations"].pop(name)
        assert registration.identity(d, reg_of(d, GERM, "lower")) == (None, [f"observation_missing:{name}"])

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
    assert ids[f"study:{CT}"]["convention"] == "lps" and ids[f"study:{CT}"]["state"] == "defined"
    for v in VARIANTS:
        for jaw in ("upper", "lower"):
            if v == "lower_only" and jaw == "upper":
                assert f"scan:{STUDY[v]}:upper" not in ids
                continue
            assert ids[f"scan:{STUDY[v]}:{jaw}"]["state"] == "defined"
            assert ids[f"canonical:{STUDY[v]}:{jaw}"]["convention"] == f"seg_canonical_{jaw}"
            assert ids[f"canonical:{STUDY[v]}:{jaw}"]["state"] == "defined"       # dental-seg settled it
    assert ids[f"occlusal_plane:{CT}:upper"]["system"] == "occlusal_plane"
    assert ids["frankfort_horizontal"]["state"] == ids["natural_head_position"]["state"] == "not_available"
    for t in doc["transforms"]:
        assert t["from"] in ids and t["to"] in ids and FR.is_rigid(t["matrix"])
        assert t["body"] == ("cranium" if t["from"].endswith(":upper") else "mandible")
    # brief 5.3: the maxilla moves with the cranium, the mandible on its own
    assert {r["jaw"]: r["body"] for r in doc["registrations"]} == {"upper": "cranium", "lower": "mandible"}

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
                  "пара неузгоджена", "не оцінено", "щелепи стоять, як у дослідженні", "чекає на рішення лікаря",
                  "нерозв'язана суперечність", "положення зуба на КПКТ і скані різне", "модуль обмежує суміщення зуба",
                  "зсув, мм", "поворот, °", "ознак дзеркалення не знайдено", "бік не перевірено перехресно"):
        assert html_text(uk).count(words) >= 1, words
    # dental-ct's mirror check is no verified side (review of phase 2, M10): no word of the page says it is
    for claim in ("бік узгоджено", "дзеркальну копію виключено", "та сама людина й ті самі зуби"):
        assert claim not in html_text(uk), claim
    geo = rebuild(case_dir)
    en = page.render(geo, lang="en", actor=CLINICIAN, day=0, params=TEST)
    assert "limits not validated" in en and "geometric" in en
    assert "http" not in en.replace("http-equiv", "")
    # the patient frame's own CBCT is no registration: no bounds of a residual to mark on its link
    t = lambda i: page.term(i, "en")  # noqa: E731
    assert page._level("geometric", t, registered=False) == t("level_geometric")
    assert page._level("geometric", t) == t("level_geometric") + " · " + t("limits_not_validated")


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


# ------------------------------------------------------------------------------------------------ the review of phase 2
def _derived(doc: dict, params=TEST) -> tuple[dict, dict, dict]:
    """({registration id: its derived fields}, {link id: link}, everything) of `doc` derived again."""
    d = registration.derive(doc, params)
    return ({r["registration_id"]: x for r, x in zip(doc["registrations"], d["registrations"])},
            {x["link_id"]: x for x in d["links"]}, d)


def test_a_contradicted_or_waiting_pair_is_never_merged(fused):
    """C1: a pair the modules contradict, one an unresolved contradiction withholds, and one that waits for the
    clinician keep no path; M11: the inventory that reads the tooth map is withheld with the merge."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for x in doc["links"]:
        if not x["link_id"].startswith("scan:"):
            continue
        reg = next(r for r in doc["registrations"] if f"scan:{r['scan_study']}:{r['jaw']}" == x["link_id"])
        stopped = reg["identity"] != "consistent" or reg["side"] != "agrees" or any(
            reg["result_id"] in c["sources"] for c in doc["contradictions"])
        assert bool(x["path"]) == (not stopped) and (x["level"] == "semantic") == stopped, x["link_id"]
        assert (x["side"], x["identity"]) == (reg["side"], reg["identity"])
    other = link(doc, f"scan:{STUDY['other']}:lower")
    assert other["side"] == "agrees" and other["reasons"] == ["pair_inconsistent", "contradiction_unresolved"]
    out = {o["output_id"]: o for o in doc["outputs"]}
    inventory = out["teeth_inventory_across_modalities"]
    assert (inventory["assessment"], inventory["reason"]) == ("not_assessed", "contradiction_unresolved")
    assert inventory["codes"] and all(c.startswith("contradiction=") for c in inventory["codes"])


def test_a_tooth_is_placed_only_as_dental_ct_carries_it_and_never_above_what_it_limits(fused):
    """C2: each reason that keeps a tooth «не суміщено», and each mark that caps a placed one at approximate."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    rid = reg["registration_id"]
    k, clean = next((i, t) for i, t in enumerate(reg["teeth"]) if t["state"] == "placed" and not t["marks"])
    assert clean["level"] == "geometric" and clean["limited"] == []
    cases = [   # an edit of the tooth's observations -> its reasons and marks
        (dict(flags=["crown_fit"]), ["crown_fit"], []),
        (dict(flags=["crown_fit", "moved"]), [], ["moved"]),            # its own transform carries it, capped
        (dict(flags=["moved"]), [], ["moved"]),
        (dict(flags=["unknown"]), ["module_flag_unknown"], []),
        (dict(cbct_tooth=clean["fdi"] + 1), ["crown_on_other_tooth"], []),
        (dict(cbct_tooth=None), ["crown_on_no_tooth"], []),
        (dict(transform=None), ["no_tooth_transform"], []),
        (dict(in_cbct=False), ["not_in_cbct"], []),
        (dict(limited=["low_confidence"]), [], ["limited_by_module"]),
        (dict(limited=None), [], ["limited_by_module"]),                # no scan-frame record says of it
        (dict(limited=None, flags=["crown_fit"]), ["crown_fit"], []),
    ]
    for edit, reasons, marks in cases:
        d = copy.deepcopy(doc)
        next(r for r in d["registrations"] if r["registration_id"] == rid)["teeth"][k].update(edit)
        by, _, _ = _derived(d)
        got = by[rid]["teeth"][k]
        assert (got["reasons"], got["marks"]) == (reasons, marks), edit
        assert got["state"] == ("not_registered" if reasons else "placed"), edit
        assert got["level"] == ("semantic" if reasons else "approximate" if marks else "geometric"), edit
        assert by[rid]["level"] == "geometric", edit                       # a tooth never lowers its jaw
    d = copy.deepcopy(doc)
    mv = next(r for r in d["registrations"] if r["registration_id"] == rid)["module_values"]
    mv["withheld_segments"] = [registration.segment_of(clean["fdi"])]
    got = _derived(d)[0][rid]["teeth"][k]
    assert (got["state"], got["reasons"]) == ("not_registered", ["numbering_withheld"])


def test_the_quadrant_dental_ct_withholds_is_neither_placed_nor_compared(germ):
    """C4 (dental-ct's rule 3.6 for an adult with a sign): the teeth of the quadrant whose numbers dental-ct does not
    assess are «не суміщено», out of the identity and of the tooth map's CBCT holders; the arithmetic needs only the
    teeth that would be placed."""
    case_dir, _ = germ
    doc = rebuild(case_dir)
    assert case.problems(doc, params=TEST) == []
    reg = reg_of(doc, GERM, "lower")
    assert reg["module_values"]["withheld_segments"] == ["lower_right"]
    quadrant = [t for t in reg["teeth"] if t["fdi"] // 10 == 4]
    assert quadrant and all(t["state"] == "not_registered" and "numbering_withheld" in t["reasons"] for t in quadrant)
    assert {t["fdi"] // 10 for t in reg["teeth"] if t["state"] == "placed"} == {3}
    assert checks(reg)["arithmetic"] == "passed"
    assert reg["module_values"]["arithmetic"]["teeth_checked"] == sorted(t["fdi"] for t in reg["teeth"]
                                                                         if not t["reasons"])
    assert not any(c.startswith(("scan_tooth_not_in_cbct:4", "cbct_tooth_not_in_scan:4"))
                   for c in next(c for c in reg["checks"] if c["check"] == "identity")["codes"])
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    withheld = ana["observations"]["numbering_withheld"]
    assert withheld and {f // 10 for f in withheld} == {4}
    tm = {t["fdi"]: t for t in doc["tooth_map"]}
    assert all(ana["result_id"] not in tm[f]["held_by"] for f in withheld) and ana["result_id"] in tm[31]["held_by"]
    fus = next(r for r in doc["module_results"] if r["kind"] == "cbct_fusion")
    assert "numbering_not_assessed=lower_right" in fus["module_blocks"]
    merged = next(o for o in doc["outputs"] if o["output_id"] == "roots_bone_merged_with_crowns")
    assert (merged["assessment"], merged["reason"]) == ("not_assessed", "awaiting_clinician")
    d = copy.deepcopy(doc)                      # a withheld number one study lacks is no difference of the pair
    reg = reg_of(d, GERM, "lower")
    reg["module_values"]["scan_teeth"].remove(44)
    assert registration.identity(d, reg) == ([], ["cbct_tooth_below_plane_not_in_scan:38"])


def test_the_best_edge_of_a_jaw_places_it(fused):
    """Two registrations of one jaw with the patient frame's CBCT, one geometric and one approximate (its document
    nobody reviewed): the jaw is placed through the geometric one."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    best = reg_of(doc, "right", "lower")
    reg = copy.deepcopy(best)
    edge = copy.deepcopy(next(t for t in doc["transforms"] if t["registration_id"] == best["registration_id"]))
    edge.update(transform_id="t-dental-ct:94:lower", registration_id="dental-ct:94:lower")
    reg.update(registration_id="dental-ct:94:lower", transform_id="t-dental-ct:94:lower")
    reg["module_values"]["document"] = dict(reg["module_values"]["document"], status="auto")
    doc["registrations"].append(reg)
    doc["transforms"].append(edge)
    by, links, _ = _derived(doc)
    assert (by["dental-ct:94:lower"]["level"], by[best["registration_id"]]["level"]) == ("approximate", "geometric")
    assert links[f"scan:{STUDY['right']}:lower"]["path"] == [best["transform_id"]]


def test_two_cbcts_whose_sides_their_module_confirms_leave_the_patient_frame_ambiguous(fused):
    """П-16: no rule picks one of two; nothing is placed."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    doc["module_results"].append(dict(copy.deepcopy(ana), result_id="dental-ct:95", study_key="cbct-b"))
    doc["studies"].append(dict(next(s for s in doc["studies"] if s["study_key"] == CT), study_key="cbct-b",
                               result_ids=["dental-ct:95"]))
    assert registration.patient_frame(doc) == ("ambiguous", [f"study:{CT}", "study:cbct-b"])
    _, links, _ = _derived(doc)
    assert all(x["level"] == "semantic" for x in links.values())
    assert links[f"scan:{STUDY['right']}:lower"]["reasons"] == ["patient_frame_ambiguous"]


def test_the_time_between_the_two_studies_of_a_pair(fused):
    """Section 8 (brief 4.4): both dated, no date withheld, and the gap within its parameter; else not geometric."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    rid = reg_of(doc, "right", "lower")["registration_id"]

    def time_of(d, params=TEST):
        by, _, _ = _derived(d, params)
        return next(c for c in by[rid]["checks"] if c["check"] == "time"), by[rid]["level"]

    assert time_of(doc) == ({"check": "time", "state": "passed", "codes": ["gap_days=0"]}, "geometric")
    d = copy.deepcopy(doc)
    for st in d["studies"]:
        st["days_from_anchor"] = {STUDY["right"]: 100}.get(st["study_key"], st["days_from_anchor"])
    assert time_of(d) == ({"check": "time", "state": "failed", "codes": ["gap_days=100"]}, "approximate")
    unset = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=1.0, cycle_closure_mm=0.01)
    assert time_of(d, unset) == ({"check": "time", "state": "not_assessed",
                                  "codes": ["param_not_set:scan_cbct_max_gap_days", "gap_days=100"]}, "approximate")
    d = copy.deepcopy(doc)
    next(st for st in d["studies"] if st["study_key"] == STUDY["right"])["days_from_anchor"] = None
    assert time_of(d) == ({"check": "time", "state": "not_assessed", "codes": [f"undated:{STUDY['right']}"]},
                          "approximate")
    d = copy.deepcopy(doc)
    d["contradictions"].append({"contradiction_id": "c99", "topic": "date", "codes": [], "withholds": "date",
                                "sources": [reg_of(d, "right", "lower")["pairing"]["cbct_result"]], "resolved": False})
    assert time_of(d)[0] == {"check": "time", "state": "not_assessed", "codes": [f"date_withheld:{CT}"]}


def test_a_stale_document_is_never_shown(fused):
    """M9: built with other parameters, its derived parts are not trusted: the page refuses it."""
    case_dir, _ = fused
    doc = rebuild(case_dir)                   # the test parameters
    with pytest.raises(ValueError, match="params.yaml"):
        page.render(doc, lang="uk", actor=CLINICIAN)
    assert page.render(doc, lang="uk", actor=CLINICIAN, params=TEST)


def test_the_layers_of_one_day_are_never_a_choice_the_platform_makes(fused):
    doc = copy.deepcopy(fused[1])
    for st in doc["studies"]:
        st["days_from_anchor"] = {STUDY["right"]: 100, STUDY["right_auto"]: 100, CT: 0}.get(st["study_key"])
    up = {x["layer"]: x for x in registration.layers_on(doc, 120, TEST)}["crowns_upper"]
    assert (up["study_key"], up["tied"], up["codes"]) == (None, sorted([STUDY["right"], STUDY["right_auto"]]),
                                                          ["studies_on_the_same_day"])
    assert (up["age_days"], up["age_check"]) == (20, "not_assessed")


def test_a_date_a_contradiction_withholds_leaves_the_cbct_layer_too(fused):
    d = copy.deepcopy(fused[1])
    ana = next(r for r in d["module_results"] if r["kind"] == "cbct_analysis")
    d["contradictions"].append({"contradiction_id": "c98", "topic": "date", "sources": [ana["result_id"]], "codes": [],
                                "withholds": "date", "resolved": False})
    cbct = {x["layer"]: x for x in registration.layers_on(d, 10, TEST)}["cbct"]
    assert (cbct["study_key"], cbct["undated"]) == (None, [CT])


def test_a_crown_on_another_cbct_tooth_is_a_numbering_contradiction_of_both_studies(fused):
    case_dir, _ = fused
    d = rebuild(case_dir)
    reg = reg_of(d, "right", "lower")
    reg["module_values"]["numbering_disagreements"] = [{"scan": 31, "cbct": 41}]
    assert registration.identity(d, reg) == (["numbering:scan=31:cbct=41"], [])
    found = [c for c in registration.contradictions(d, frozenset()) if c["topic"] == "tooth_numbering"]
    assert len(found) == 1 and found[0]["withholds"] == "link"
    assert found[0]["sources"] == sorted({reg["pairing"]["scan_result"], reg["pairing"]["cbct_result"],
                                          reg["result_id"]})
    assert found[0]["codes"][:2] == ["scan_fdi=31", "cbct_fdi=41"]


def test_the_arithmetic_names_a_tooth_or_a_point_it_cannot_check(fused):
    case_dir, doc = fused
    reg = reg_of(doc, "right", "lower")
    res = {r["result_id"]: r for r in doc["module_results"]}

    def raw(rid):
        return json.loads((case_dir / res[rid]["path"]).read_text(encoding="utf-8"))

    jaw = adapters.fusion_geometry(raw(reg["result_id"]))["jaws"]["lower"]
    sf = adapters.scan_frame_geometry(raw(reg["pairing"]["scan_frame_result"]))
    lps = adapters.planner_geometry(raw(reg["pairing"]["lps_planner_result"]))
    assert registration._arithmetic(jaw, sf, lps, "lower")["problems"] == []
    f = min(t for t in sf["teeth"] if t // 10 in (3, 4))
    gone = copy.deepcopy(jaw)
    del gone["teeth"][f]
    assert f"tooth={f}:not_in_fusion" in registration._arithmetic(gone, sf, lps, "lower")["problems"]
    point = sorted(sf["teeth"][f]["points"])[0]
    short = copy.deepcopy(lps)
    del short["teeth"][f]["points"][point]
    assert f"tooth={f}:{point}:not_in_planner" in registration._arithmetic(jaw, sf, short, "lower")["problems"]


def test_a_tooth_that_would_be_placed_but_the_arithmetic_did_not_check_fails_it(fused, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    f = next(t["fdi"] for t in reg["teeth"] if not t["reasons"])
    sf = next(r for r in doc["module_results"] if r["result_id"] == reg["pairing"]["scan_frame_result"])
    data = json.loads((case_dir / sf["path"]).read_text(encoding="utf-8"))
    del data["teeth"][str(f)]
    (case_dir / sf["path"]).write_text(json.dumps(data), encoding="utf-8")
    bad = reg_of(rebuild(case_dir), "right", "lower")
    arithmetic = next(c for c in bad["checks"] if c["check"] == "arithmetic")
    assert (arithmetic["state"], arithmetic["codes"]) == ("failed", [f"tooth={f}:not_checked"])
    tooth = next(t for t in bad["teeth"] if t["fdi"] == f)
    assert tooth["limited"] is None and "limited_by_module" in tooth["marks"] and tooth["level"] == "approximate"


def test_the_cycle_points_are_the_bodys_own_teeth(fused):
    _, doc = fused
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    centres = ana["observations"]["tooth_centroids"]
    for body, quadrants in (("cranium", (1, 2)), ("mandible", (3, 4))):
        assert sorted(registration._points(doc, f"study:{CT}", body)) == sorted(
            tuple(p) for f, p in centres.items() if int(f) // 10 in quadrants)
    assert registration._points(doc, f"scan:{STUDY['right']}:upper", "mandible") == []
    assert registration._points(doc, f"scan:{STUDY['right']}:lower", "mandible")


def test_a_cbct_with_no_accepted_result_defines_no_frame(fused):
    doc = copy.deepcopy(fused[1])
    for r in doc["module_results"]:
        if r["study_key"] == CT:
            r["accepted"] = False
    doc["registrations"], doc["transforms"] = [], []
    frames = {f["frame_id"]: f for f in registration.frame_register(doc)}
    assert frames[f"study:{CT}"]["state"] == "not_defined" and frames["patient"]["state"] == "not_defined"
    _, links, _ = _derived(doc)
    assert links[f"study:{CT}"]["reasons"] == ["no_result"]


def test_dental_segs_unsettled_orientation_leaves_its_canonical_frame_not_settled(fused):
    doc = copy.deepcopy(fused[1])
    seg_id = reg_of(doc, "right", "lower")["pairing"]["scan_result"]
    next(r for r in doc["module_results"] if r["result_id"] == seg_id)["observations"]["orientation_settled"] = False
    frames = {f["frame_id"]: f for f in registration.frame_register(doc)}
    assert frames[f"canonical:{STUDY['right']}:lower"]["state"] == "not_settled"
    assert frames[f"scan:{STUDY['right']}:lower"]["state"] == "defined"


def test_an_ambiguous_scan_frame_places_nothing(fused):
    """Two dental-seg results of one jaw of a visit, of two meshes: no rule picks one, nothing is placed."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    seg = next(r for r in doc["module_results"] if r["result_id"] == reg_of(doc, "right", "lower")["pairing"]
               ["scan_result"])
    twin = dict(copy.deepcopy(seg), result_id="dental-seg:99")
    twin["observations"]["input_sha256"] = "0" * 64
    doc["module_results"].append(twin)
    next(s for s in doc["studies"] if s["study_key"] == STUDY["right"])["result_ids"].append("dental-seg:99")
    _, links, d = _derived(doc)
    assert {f["frame_id"]: f for f in d["frames"]}[f"scan:{STUDY['right']}:lower"]["state"] == "ambiguous"
    assert links[f"scan:{STUDY['right']}:lower"]["reasons"] == ["scan_frames_ambiguous"]


def test_a_pairing_across_module_versions_or_volumes_is_refused(fused):
    case_dir, _ = fused
    doc = rebuild(case_dir)
    for edit in (lambda r: r.update(module_version="9.9.9"),
                 lambda r: r["observations"].update(labels_sha256="0" * 64)):
        d = copy.deepcopy(doc)
        edit(next(r for r in d["module_results"] if r["result_id"] == reg_of(d, "right", "lower")["pairing"]
                  ["cbct_result"]))
        assert any("its cbct_result is not of the fusion's volume, labels and module version" in x
                   for x in registration.structure_problems(d))
    a = {"observations": {"image_sha256": "a" * 64, "labels_sha256": "b" * 64}, "module_version": "1"}
    assert registration._same_volume(a, copy.deepcopy(a))
    assert not registration._same_volume(a, dict(a, module_version="2"))


def test_every_jaw_of_a_fusion_is_a_registration(fused):
    case_dir, _ = fused
    d = rebuild(case_dir)
    rid = reg_of(d, "right", "upper")["registration_id"]
    d["registrations"] = [r for r in d["registrations"] if r["registration_id"] != rid]
    assert any("its registrations are not its jaws" in x for x in registration.structure_problems(d))


def test_the_merged_output_names_what_keeps_each_jaw_from_the_geometric_level(fused):
    """Without the contradictions (a copy): the jaws the avatar places, each one's level, its capped teeth, and why
    each other one is not placed."""
    case_dir, _ = fused
    d = rebuild(case_dir)
    d["contradictions"] = []
    registration.apply(d, TEST)
    validation_of, _ = capabilities.validation_entries(d["module_results"])
    merged = next(o for o in capabilities.assess(d, validation_of) if o["output_id"] == "roots_bone_merged_with_crowns")
    assert merged["assessment"] == "available"
    blocks = merged["platform_blocks"]

    def rid(v, jaw):
        return f"registration={reg_of(d, v, jaw)['registration_id']}"

    capped = sum(t["state"] == "placed" and t["level"] == "approximate" for t in reg_of(d, "right", "lower")["teeth"])
    assert capped and f"{rid('right', 'lower')}:teeth_approximate={capped}" in blocks
    assert f"{rid('right_auto', 'lower')}:level=approximate" in blocks
    assert f"{rid('right', 'upper')}:link=awaiting_clinician" in blocks
    assert {f"{rid('mirrored', 'lower')}:link=pair_inconsistent", f"{rid('mirrored', 'lower')}:link=laterality_conflict"
            } <= set(blocks)
    assert {"approximate_link", "limits_not_validated"} <= set(merged["notices"])


def test_two_meshes_of_one_jaw_in_a_visit_are_ambiguous(fused, scans, tmp_path):
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    case_dir = copy_of(fused, tmp_path)
    sid = made["variants"]["right"]["scan_ids"]["upper"]
    raw = (scans / "scans/right" / f"{sid}.ply").read_bytes() + b"\n"       # another file of the same jaw
    (tmp_path / "in3").mkdir()
    (tmp_path / "in3" / "u.ply").write_bytes(raw)
    intake.intake(tmp_path / "in3", case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": {
        hashlib.sha256(raw).hexdigest(): {"role": "intraoral_scan_upper", "study": STUDY["right"]}}}, CLINICIAN)
    first = [s for s in orchestrate.load_state(case_dir)["steps"] if not s["partner"]]
    planned = next(s for s in orchestrate.plan_fusions(case_dir, first) if s["partner"] == STUDY["right"])
    assert (planned["state"], planned["reasons"]) == ("blocked", ["inputs_ambiguous"])
    assert "scan_mesh.upper=2" in planned["codes"] and planned["commands"] == []


def test_a_mesh_dental_ct_would_not_read_as_dental_seg_labelled_it_blocks_its_visit(fused, tmp_path):
    """Only a PLY is read alike by both modules (an OBJ's reader may split a vertex by its texture coordinates)."""
    case_dir = copy_of(fused, tmp_path)
    rep = json.loads((case_dir / "intake_report.json").read_text(encoding="utf-8"))
    entry = next(e for e in rep["files"] if e.get("module") == "dental-seg" and e.get("study_key") == STUDY["right"])
    doc = json.loads((case_dir / entry["path"]).read_text(encoding="utf-8"))
    doc["mesh"]["format"] = "obj"
    raw = json.dumps(doc).encode()
    (case_dir / entry["path"]).write_bytes(raw)
    entry["sha256"] = hashlib.sha256(raw).hexdigest()         # as if the intake had taken this document
    (case_dir / "intake_report.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    first = [s for s in orchestrate.load_state(case_dir)["steps"] if not s["partner"]]
    planned = next(s for s in orchestrate.plan_fusions(case_dir, first) if s["partner"] == STUDY["right"])
    assert (planned["state"], planned["reasons"]) == ("blocked", ["not_implemented_in_this_version"])
    assert f"scan_mesh_format.{doc['jaw']}=obj" in planned["codes"]


def test_a_fusion_run_whose_fusion_the_platform_refuses_is_no_fusion(fused, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    steps = orchestrate.load_state(case_dir)["steps"]
    step = copy.deepcopy(next(s for s in steps if s["partner"] == STUDY["right"]))
    out = next(o for o in step["outputs"] if json.loads((case_dir / o["path"]).read_text(encoding="utf-8"))
               ["schema_version"] == "ct_fusion.v0.2")
    data = json.loads((case_dir / out["path"]).read_text(encoding="utf-8"))
    data["schema_version"] = "ct_fusion.v9.9"
    (case_dir / out["path"]).write_text(json.dumps(data), encoding="utf-8")
    orchestrate._judge(case_dir, step, steps)
    assert (step["state"], step["reasons"]) == ("failed", ["results_not_accepted"]) and step["codes"]


def test_a_day_or_a_mandible_state_declared_after_a_run_keeps_its_results(fused, tmp_path):
    """The runs start from the inputs and the stage and age at each study; a study's day or its mandible state is
    the case's to derive from (manifest.basis)."""
    case_dir = copy_of(fused, tmp_path)
    before = manifest.basis(case_dir)
    assert orchestrate.load_state(case_dir)["basis"] == before
    declare.declare(case_dir, CLINICIAN, days_from_anchor={STUDY["right"]: 12}, mandible_state={CT: "habitual_occlusion"})
    stored = case.load(case_dir / "case.json")
    assert manifest.basis(case_dir) == before and len(stored["registrations"]) == 2 * len(VARIANTS) - 1
    assert next(s for s in stored["studies"] if s["study_key"] == STUDY["right"])["days_from_anchor"] == 12
    declare.declare(case_dir, CLINICIAN, age_at_study={CT: (30, "years")})
    assert manifest.basis(case_dir) != before
    assert case.load(case_dir / "case.json")["registrations"] == []      # until the orchestrator runs again


def test_a_document_of_the_other_jaw_is_never_paired(fused, tmp_path):
    """dental-ct's record says which jaw each document it read is of; a document of the upper jaw named for the
    lower one pairs with no dental-seg result: no scan study, no transform."""
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    fusion = next(r for r in doc["module_results"] if r["result_id"] == reg_of(doc, "right", "lower")["result_id"])
    data = json.loads((case_dir / fusion["path"]).read_text(encoding="utf-8"))
    for entry in data["scan_inputs"]:
        for d in entry["documents"]:
            d["jaw"] = {"upper": "lower", "lower": "upper"}[d["jaw"]]
    (case_dir / fusion["path"]).write_text(json.dumps(data), encoding="utf-8")
    again = rebuild(case_dir)
    assert case.problems(again, params=TEST) == []
    for i, reg in enumerate(again["registrations"]):
        if reg["result_id"] == fusion["result_id"]:
            assert (reg["pairing"]["scan_result"], reg["scan_study"], reg["transform_id"]) == (None, None, None)
            assert again["null_reasons"][f"/registrations/{i}/pairing/scan_result"]["codes"] == \
                ["document_of_another_jaw"]


# ------------------------------------------------------------------- the field of view and a tooth that moved (Д-21)
def test_a_jaw_out_of_the_cbcts_field_of_view_is_not_compared_and_the_other_jaw_is_placed(fov):
    """A CBCT of the lower jaw alone: dental-ct's inventory writes the upper jaw out of its field of view and its
    fusion registers no upper jaw. That is no difference between the two studies - neither a cause nor a
    contradiction - and the upper scan is not placed; the lower jaw is merged as in any case."""
    case_dir, _ = fov
    doc = rebuild(case_dir)
    assert case.problems(doc, params=TEST) == []
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    assert ana["observations"]["missing_not_assessed"] == {"upper": ["missing_upper=out_of_fov"]}
    assert "inventory.not_assessed.missing_upper=out_of_fov" in ana["module_blocks"]
    up, low = reg_of(doc, "right", "upper"), reg_of(doc, "right", "lower")
    assert not up["module_values"]["registered"] and up["module_values"]["cbct_teeth"] == []
    ident = next(c for c in up["checks"] if c["check"] == "identity")
    assert (ident["state"], ident["codes"]) == (
        "not_assessed", ["jaw_not_registered", "cbct_inventory_not_assessed:missing_upper=out_of_fov"])
    assert up["identity"] == "not_assessed" and all(t["state"] == "not_registered" for t in up["teeth"])
    assert not any(f"registration={up['registration_id']}" in c["codes"] for c in doc["contradictions"])
    upper = link(doc, f"scan:{STUDY['right']}:upper")
    assert (upper["level"], upper["path"], upper["reasons"]) == ("semantic", [], ["no_registration"])
    assert low["module_values"]["registered"] and low["identity"] == "consistent" and low["level"] == "geometric"
    lower = link(doc, f"scan:{STUDY['right']}:lower")
    assert (lower["level"], lower["path"]) == ("geometric", [low["transform_id"]])
    d = copy.deepcopy(doc)              # without dental-ct's word on its field of view, a jaw it could not register
    next(r for r in d["module_results"] if r["kind"] == "cbct_analysis")["observations"]["missing_not_assessed"] = {}
    assert registration.identity(d, reg_of(d, "right", "upper")) == (["jaw_not_registered"], [])


def test_a_scan_tooth_the_cbct_lacks_where_dental_ct_does_not_assess_the_missing_teeth_is_no_difference(fused):
    """The scan of another anatomy holds 34 and 35, which the CBCT lacks: two causes and two contradictions. Had
    dental-ct written that it cannot tell missing from out of view in the lower jaw, their absence is no difference:
    the identity is not assessed, for the clinician, and the pair still waits - nothing is merged."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "other", "lower")
    assert registration.identity(doc, reg) == (["scan_tooth_not_in_cbct:34", "scan_tooth_not_in_cbct:35"], [])
    d = copy.deepcopy(doc)
    ana = next(r for r in d["module_results"] if r["kind"] == "cbct_analysis")
    ana["observations"]["missing_not_assessed"] = {"lower": ["missing_lower=dependency:teeth_lower"]}
    assert registration.identity(d, reg_of(d, "other", "lower")) == ([], [
        "cbct_inventory_not_assessed:missing_lower=dependency:teeth_lower",
        "scan_tooth_not_assessed_in_cbct:34", "scan_tooth_not_assessed_in_cbct:35"])
    rid = reg["registration_id"]
    assert not any(f"registration={rid}" in c["codes"] for c in registration.contradictions(d, frozenset()))
    assert any(f"registration={rid}" in c["codes"] for c in registration.contradictions(doc, frozenset()))
    by, links, _ = _derived(d)
    assert by[rid]["identity"] == "not_assessed"
    assert links[f"scan:{STUDY['other']}:lower"]["path"] == []
    mirrored = reg_of(d, "mirrored", "lower")               # a CBCT tooth the scan lacks is still a difference
    assert registration.identity(d, mirrored)[0] == ["cbct_tooth_not_in_scan:38", "cbct_tooth_not_in_scan:44",
                                                     "cbct_tooth_not_in_scan:45"]
    ana["observations"].pop("missing_not_assessed")         # what the comparison needs, missing: no pass
    assert registration.identity(d, reg_of(d, "other", "lower")) == (None, ["observation_missing:missing_not_assessed"])


def test_a_tooth_moved_between_the_studies_is_measured_by_dental_ct_and_never_placed_geometric(fov, scans):
    """Two crowns of the lower jaw moved between the CBCT and the scan by known amounts. dental-ct flags both as
    «tooth position differs between CBCT and scan»; the one whose crown still sits on its CBCT tooth is drawn with
    its own transform, `approximate`; the one that sits on no CBCT tooth is «не суміщено». dental-ct's p95 crown fit
    of the jaw is its teeth's p95, which the moved crown sets: with a bound below it the pair is inconsistent and not
    merged; with one above it the jaw is geometric and only its teeth are capped."""
    case_dir, _ = fov
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    planted = {int(f): d for f, d in made["variants"]["moved"]["moved_teeth_mm"].items()}
    assert planted == {43: 0.8, 33: 2.0}
    loose = rebuild(case_dir, LOOSE)
    reg = reg_of(loose, "moved", "lower")
    teeth = {t["fdi"]: t for t in reg["teeth"]}
    assert all("moved" in teeth[f]["flags"] and teeth[f]["moved_mm"] is not None for f in planted)
    near, far = teeth[43], teeth[33]          # dental-ct also limits both in the scan's frame (low confidence)
    assert (near["cbct_tooth"], near["state"], near["level"]) == (43, "placed", "approximate")
    assert near["marks"] == ["limited_by_module", "moved"] and "low_confidence" in near["limited"]
    assert (far["cbct_tooth"], far["state"], far["reasons"]) == (None, "not_registered", ["crown_on_no_tooth"])
    right = {t["fdi"]: t for t in reg_of(loose, "right", "lower")["teeth"]}    # the same teeth, not moved
    assert all(right[f]["moved_mm"] < teeth[f]["moved_mm"] for f in planted)
    assert (reg["identity"], reg["level"]) == ("consistent", "geometric")
    assert link(loose, f"scan:{STUDY['moved']}:lower")["path"] == [reg["transform_id"]]
    doc = rebuild(case_dir)
    reg = reg_of(doc, "moved", "lower")
    residual = next(c for c in reg["checks"] if c["check"] == "residual")
    assert residual["state"] == "failed" and reg["module_values"]["crown_fit_p95_mm"] > 1.0
    assert reg["identity"] == "pair_inconsistent" and "crown_fit_above_bound" in next(
        c for c in reg["checks"] if c["check"] == "identity")["codes"]
    stopped = link(doc, f"scan:{STUDY['moved']}:lower")
    assert (stopped["level"], stopped["path"], stopped["reasons"]) == ("semantic", [], ["pair_inconsistent"])


# --------------------------------------------------------------------- the re-check of 01.12 (findings 1-12)
def _contradiction(d: dict, sources: list[str], withholds: str, topic: str = "age") -> None:
    d["contradictions"].append({"contradiction_id": f"c{len(d['contradictions']) + 1}", "topic": topic,
                                "sources": sources, "codes": [], "withholds": withholds, "resolved": False})


def test_a_jaw_whose_every_number_dental_ct_withholds_is_neither_compared_nor_merged(germ):
    """Finding 1: with every number of the jaw withheld nothing is compared, so nothing agrees; the jaw rests on no
    number anybody assesses (common teeth 0), and it waits for the clinician."""
    case_dir, _ = germ
    doc = rebuild(case_dir)
    d = copy.deepcopy(doc)
    reg = reg_of(d, GERM, "lower")
    reg["module_values"]["withheld_segments"] = ["lower_left", "lower_right"]
    assert registration.identity(d, reg) == (None, ["teeth_compared=0"])
    by, links, _ = _derived(d)
    mine = by[reg["registration_id"]]
    common = next(c for c in mine["checks"] if c["check"] == "common_teeth")
    assert common["state"] == "failed" and common["codes"][0] == "common_teeth=0"
    assert common["codes"][1].startswith("common_teeth_withheld=")
    assert mine["identity"] == "not_assessed" and mine["level"] == "approximate"
    assert links[f"scan:{STUDY[GERM]}:lower"]["path"] == []
    common = next(c for c in reg_of(doc, GERM, "lower")["checks"] if c["check"] == "common_teeth")
    assert common["state"] == "passed" and "common_teeth_withheld=6" in common["codes"]   # the quadrant of 44


def test_a_jaw_placed_with_none_of_its_teeth_makes_no_merge(fused):
    """Finding 1: a jaw the avatar places, every tooth of which is «не суміщено», is named and counted as not placed."""
    case_dir, _ = fused
    d = rebuild(case_dir)
    d["contradictions"] = []
    reg = reg_of(d, "right", "lower")
    for t in reg["teeth"]:
        t["flags"] = ["crown_fit"]
    registration.apply(d, TEST)
    validation_of = {(v["module"], v["module_version"]): v["state"] for v in d["validation"]}
    merged = next(o for o in capabilities.assess(d, validation_of) if o["output_id"] == "roots_bone_merged_with_crowns")
    rid = f"registration={reg['registration_id']}"
    assert f"{rid}:teeth_placed=0" in merged["platform_blocks"]
    assert not any(c.startswith(rid + ":level=") for c in merged["platform_blocks"])


def test_the_fusion_waits_for_the_scan_visits_stage_and_age(fused, tmp_path):
    """Finding 2: the scan's numbers rest on the stage and the age at its own visit (П-11), not only at the CBCT."""
    case_dir = copy_of(fused, tmp_path)
    path = case_dir / "declarations.json"
    decl = json.loads(path.read_text(encoding="utf-8"))
    for name in ("dentition_stage", "age_at_study"):
        decl[name].pop(STUDY["right"])
    path.write_text(json.dumps(decl), encoding="utf-8")
    first = [s for s in orchestrate.load_state(case_dir)["steps"] if not s["partner"]]
    step = next(s for s in orchestrate.plan_fusions(case_dir, first) if s["partner"] == STUDY["right"])
    assert (step["state"], step["reasons"], step["codes"]) == ("awaiting_clinician", ["awaiting_clinician"], [
        f"clinical_input.dentition_stage.{STUDY['right']}=null", f"clinical_input.age_at_study.{STUDY['right']}=null"])
    assert all(s["state"] == "queued" for s in orchestrate.plan_fusions(case_dir, first)
               if s["partner"] == STUDY["lower_only"])


def test_numbers_without_the_clinicians_stage_and_age_are_compared_placed_and_listed_by_nobody(fused):
    """Finding 2: a registration whose scan visit has no stage declared compares nothing, waits for the clinician,
    and neither it nor the visit's documents hold a number of the tooth map; the merge names the missing
    declaration."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    d = copy.deepcopy(doc)
    key = STUDY["right"]
    d["clinical_input"]["dentition_stage"][key] = None
    reg = reg_of(d, "right", "lower")
    assert registration.identity(d, reg) == (None, [f"clinical_input.dentition_stage.{key}=null"])
    d["contradictions"] = capabilities.contradictions(d)
    registration.apply(d, TEST)
    assert reg_of(d, "right", "lower")["identity"] == "not_assessed"
    assert link(d, f"scan:{key}:lower")["path"] == [] and "awaiting_clinician" in link(d, f"scan:{key}:lower")["reasons"]
    mine = {r["result_id"] for r in d["module_results"] if r["study_key"] == key}
    assert mine and not any(set(x["held_by"]) & mine for x in d["tooth_map"])
    assert not any(g["registration_id"].startswith(reg["result_id"]) for x in d["tooth_map"] for g in x["registrations"])
    assert any(set(x["held_by"]) & mine for x in doc["tooth_map"])          # declared: they do
    d["contradictions"] = []                     # as in the test of the merged output: the jaws others place
    registration.apply(d, TEST)
    validation_of = {(v["module"], v["module_version"]): v["state"] for v in d["validation"]}
    merged = next(o for o in capabilities.assess(d, validation_of) if o["output_id"] == "roots_bone_merged_with_crowns")
    assert merged["assessment"] == "available" and "numbers_withheld" in merged["notices"]
    assert f"clinical_input.dentition_stage.{key}=null" in merged["platform_blocks"]


def test_a_failed_fusion_run_stays_in_sight_and_enters_no_registration(fused, tmp_path):
    """Finding 3: a fusion run whose scan-frame file the platform refuses has failed; its fusion, which the platform
    would accept, is kept in the case refused (`run_failed`) and makes no registration, no edge, no link."""
    case_dir = copy_of(fused, tmp_path)
    state = orchestrate.load_state(case_dir)
    step = next(s for s in state["steps"] if s["partner"] == STUDY["right"])
    sf = next(o for o in step["outputs"] if json.loads((case_dir / o["path"]).read_text(encoding="utf-8"))
              ["schema_version"] == "planner_scan_frame.v1")
    data = json.loads((case_dir / sf["path"]).read_text(encoding="utf-8"))
    data["a_key_dental_ct_does_not_write"] = True
    raw = json.dumps(data).encode()
    (case_dir / sf["path"]).write_bytes(raw)
    sf["sha256"] = hashlib.sha256(raw).hexdigest()
    orchestrate._judge(case_dir, step, state["steps"])
    assert (step["state"], step["codes"]) == ("failed", ["unexpected_keys"]) and len(step["outputs"]) == 2
    orchestrate._write_state(case_dir, state)
    doc = manifest.refresh(case_dir)
    mine = [r for r in doc["module_results"] if r["path"] in {o["path"] for o in step["outputs"]}]
    assert sorted(r["rejection"]["code"] for r in mine) == ["run_failed", "unexpected_keys"]
    assert not any(r["accepted"] for r in mine)
    assert not any(reg["scan_study"] == STUDY["right"] for reg in doc["registrations"])
    assert all(link(doc, f"scan:{STUDY['right']}:{j}")["path"] == [] for j in ("upper", "lower"))


def test_a_contradiction_through_another_fusion_of_the_same_pair_stops_the_jaw(fused):
    """Finding 4: two fusions of one scan visit and CBCT are one pair; a laterality contradiction found through the
    one the intake brought stops the jaw's link through the platform's own, which names the worst side of the two."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right_auto", "lower")
    a = reg["result_id"]
    fus = next(r for r in doc["module_results"] if r["result_id"] == a)
    b = "dental-ct:99"                  # its edge sorts after a's: a's is the best edge of the jaw
    assert b not in {r["result_id"] for r in doc["module_results"]} and f"t-{a}:lower" < f"t-{b}:lower"
    doc["module_results"].append(dict(copy.deepcopy(fus), result_id=b, given=[],
                                      observations=dict(fus["observations"], jaws=["lower"])))
    nb = copy.deepcopy(reg)
    nb.update(registration_id=f"{b}:lower", result_id=b, transform_id=f"t-{b}:lower")
    nb["module_values"].update(handedness="mirrored_copy_fits_better", possibly_mirrored=True,
                               given_scan_meshes_sha256=[], given_scan_documents_sha256=[])
    doc["registrations"].append(nb)
    edge = copy.deepcopy(next(t for t in doc["transforms"] if t["registration_id"] == reg["registration_id"]))
    edge.update(transform_id=f"t-{b}:lower", registration_id=f"{b}:lower",
                source={"result_id": b, "pointer": "/lower/transform_scan_to_cbct"})
    doc["transforms"].append(edge)
    assert registration.structure_problems(doc) == []
    doc["contradictions"] = capabilities.contradictions(doc)
    assert any(c["topic"] == "laterality" and b in c["sources"] for c in doc["contradictions"])
    assert registration._stopped_by_contradiction(doc, reg)          # through b, for a's registration
    registration.apply(doc, TEST)
    x = link(doc, f"scan:{STUDY['right_auto']}:lower")
    assert (x["level"], x["path"], x["side"]) == ("semantic", [], "laterality_conflict")
    assert {"laterality_conflict", "contradiction_unresolved"} <= set(x["reasons"])


def test_one_jaws_mirror_sign_of_dental_seg_is_that_jaws_only(fused, tmp_path):
    """Finding 5: dental-ct reads the two jaws of a visit as one scan path; dental-seg's mirror sign on the upper
    document is the upper jaw's (dental-ct's own _seg_flags_jaw), not the lower's. A warning of the path no document
    carries is attributed to no jaw in particular: to both."""
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    fusion = next(r for r in doc["module_results"] if r["result_id"] == reg_of(doc, "right", "lower")["result_id"])
    path = case_dir / fusion["path"]
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = data["scan_inputs"][0]
    assert sorted(d["jaw"] for d in entry["documents"]) == ["lower", "upper"]
    for d in entry["documents"]:
        d["seg_possibly_mirrored"] = d["jaw"] == "upper"
    entry["warnings"] = sorted(set(entry.get("warnings") or []) | {"seg_possibly_mirrored"})
    path.write_text(json.dumps(data), encoding="utf-8")
    again = rebuild(case_dir)
    up, low = reg_of(again, "right", "upper"), reg_of(again, "right", "lower")
    assert (up["module_values"]["seg_possibly_mirrored"], low["module_values"]["seg_possibly_mirrored"]) == (True, False)
    assert checks(low)["mirror_excluded"] == "passed" and low["side"] == "agrees"
    assert "laterality_conflict" in next(c for c in up["checks"] if c["check"] == "mirror_excluded")["codes"]
    lat = [c for c in again["contradictions"] if c["topic"] == "laterality"
           and f"registration={up['registration_id']}" in c["codes"]]
    assert lat and not any(c["topic"] == "laterality" and f"registration={low['registration_id']}" in c["codes"]
                           for c in again["contradictions"])
    for d in entry["documents"]:
        d["seg_possibly_mirrored"] = False
    path.write_text(json.dumps(data), encoding="utf-8")
    again = rebuild(case_dir)
    assert all(reg_of(again, "right", j)["module_values"]["seg_possibly_mirrored"] for j in ("upper", "lower"))


def test_a_cbct_whose_analysis_a_contradiction_or_its_module_withholds_defines_no_patient_frame(fused):
    """Finding 6 and a gap of the re-check: the patient frame rests on an analysis nothing withholds."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    assert registration.patient_frame(doc) == ("defined", [f"study:{CT}"])
    d = copy.deepcopy(doc)
    _contradiction(d, ["clinical_input", ana["result_id"]], "result")
    assert registration.patient_frame(d) == ("not_defined", [])
    by, links, _ = _derived(d)
    assert not any(ana["result_id"] in x["held_by"] for x in registration.tooth_map(d, by))
    assert (links[f"study:{CT}"]["level"], links[f"study:{CT}"]["reasons"]) == ("semantic", ["contradiction_unresolved"])
    assert all(x["path"] == [] for x in links.values())
    d = copy.deepcopy(doc)
    next(r for r in d["module_results"] if r["result_id"] == ana["result_id"])["whole_result_blocked"] = True
    assert registration.patient_frame(d) == ("not_defined", [])


def test_a_planner_file_of_dental_ct_without_points_beside_a_fusion_is_no_planner(fused, tmp_path):
    """Finding 7: dental-ct's own `status: not_assessable` LPS export is accepted and holds no points; it pairs with
    no registration (the arithmetic is not assessed), and the case builds."""
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    lps = next(r for r in doc["module_results"] if r["kind"] == "cbct_planner_lps")
    path = case_dir / lps["path"]
    data = json.loads(path.read_text(encoding="utf-8"))
    na = {k: data[k] for k in ("schema_version", "study_id", "patient_pseudo_id", "case_id", "study_kind", "validation",
                               "research_use_only", "review", "qa", "provenance") if k in data}
    na.update(status="not_assessable", reasons=["mixed_dentition"])
    path.write_text(json.dumps(na), encoding="utf-8")
    again = rebuild(case_dir)
    assert case.problems(again, params=TEST) == []
    redone = next(r for r in again["module_results"] if r["path"] == lps["path"])
    assert redone["accepted"] and redone["whole_result_blocked"]
    for i, reg in enumerate(again["registrations"]):
        assert reg["pairing"]["lps_planner_result"] is None and reg["module_values"]["arithmetic"] is None
        assert again["null_reasons"][f"/registrations/{i}/pairing/lps_planner_result"]["codes"] == \
            ["planner_without_points"]
        assert checks(reg)["arithmetic"] == "not_assessed"


def test_a_later_module_file_of_the_intake_is_part_of_what_a_run_starts_from(fused, scans, tmp_path):
    """Finding 8: a fusion reads the dental-seg documents the intake took; a later one changes what the runs start
    from, so the case holds none of their results until the orchestrator runs again."""
    case_dir = copy_of(fused, tmp_path)
    before = manifest.basis(case_dir)
    _more_documents(scans, case_dir, "reviewed")
    assert manifest.basis(case_dir) != before
    doc = case.load(case_dir / "case.json")
    assert doc["registrations"] == [] and not any("-run-" in r["path"] for r in doc["module_results"])


def test_the_page_refuses_a_document_its_parser_refuses_and_shows_the_residuals(fused, tmp_path):
    """Findings 9 and 10: an edited link is never shown; the jaw's crown fit and each tooth's residual are (brief
    5.3: the residuals per tooth are seen by the clinician)."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    text = page.render(doc, actor=CLINICIAN, params=TEST)
    reg = reg_of(doc, "right", "lower")
    for word in ("page_crown_fit", "page_median", "page_tooth_residuals"):
        assert page.term(word, "uk") in text
    assert f"<code>{reg['module_values']['crown_fit_p95_mm']}</code>" in text
    tooth = next(t for t in reg["teeth"] if t["residual_median_mm"] is not None)
    assert f"<code>{tooth['fdi']}</code> {tooth['residual_median_mm']}" in text
    d = copy.deepcopy(doc)
    x = link(d, f"scan:{STUDY['mirrored']}:lower")
    x.update(level="geometric", reasons=[], path=[reg_of(d, "mirrored", "lower")["transform_id"] or "t-x"])
    with pytest.raises(ValueError, match="rules of its parser"):
        page.render(d, actor=CLINICIAN, params=TEST)


def test_what_the_re_check_found_no_test_holds(fused):
    """Finding 12: a contradiction on the scan's own result stops its pair; dental-seg's own mirror flags make a
    laterality contradiction; a result its module withholds whole holds no number of the tooth map; a layer is
    shown on the very day of its study; the documents given are part of the hashes check."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    seg = reg["pairing"]["scan_result"]
    d = copy.deepcopy(doc)
    _contradiction(d, ["clinical_input", seg], "result", "dentition_stage")
    assert registration._stopped_by_contradiction(d, reg_of(d, "right", "lower"))
    d = copy.deepcopy(doc)
    next(r for r in d["module_results"] if r["result_id"] == seg)["observations"]["mirror_flags"] = ["possibly_mirrored"]
    assert any(c["topic"] == "laterality" and f"registration={reg['registration_id']}" in c["codes"]
               for c in registration.contradictions(d, frozenset()))
    d = copy.deepcopy(doc)
    next(r for r in d["module_results"] if r["result_id"] == seg)["whole_result_blocked"] = True
    assert not any(seg in x["held_by"] for x in registration.tooth_map(d, _derived(d)[0]))
    assert any(seg in x["held_by"] for x in doc["tooth_map"])
    right = next(s for s in doc["studies"] if s["study_key"] == STUDY["right"])
    on_day = {x["layer"]: x for x in registration.layers_on(doc, right["days_from_anchor"], TEST)}
    assert STUDY["right"] in {on_day["crowns_lower"]["study_key"], *on_day["crowns_lower"]["tied"]}
    d = copy.deepcopy(doc)
    reg_of(d, "right", "lower")["module_values"].update(given_scan_meshes_sha256=[],
                                                        given_scan_documents_sha256=["0" * 64])
    hashes = next(c for c in registration.registration_checks(d, reg_of(d, "right", "lower"), TEST, [])
                  if c["check"] == "scan_hashes")
    assert (hashes["state"], hashes["codes"]) == ("failed", ["files_read_are_not_the_files_given"])


# --------------------------------------------------------------- the second re-check of 01.12 (findings 1-7)
def test_no_number_of_a_registration_whose_numbers_are_withheld_is_shown_on_the_page(fused, germ):
    """Finding 1: without the scan visit's stage the page shows how many teeth and why - no number (a contradiction
    and the module: the tests of Д-32 and Д-36 below); the residuals per tooth leave out the numbers dental-ct
    withholds (each is listed «не суміщено» with its reason)."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    key = STUDY["right"]
    reg = reg_of(doc, "right", "lower")
    numbers = [t["fdi"] for t in reg["teeth"]]
    d = copy.deepcopy(doc)
    d["clinical_input"]["dentition_stage"][key] = None
    d["contradictions"] = capabilities.contradictions(d)
    registration.apply(d, TEST)
    validation_of = {(v["module"], v["module_version"]): v["state"] for v in d["validation"]}
    d["outputs"] = capabilities.assess(d, validation_of)
    d["null_reasons"][f"/clinical_input/dentition_stage/{key}"] = {"reason": "awaiting_clinician"}
    assert case.problems(d, params=TEST) == []
    text = page.render(d, actor=CLINICIAN, params=TEST)
    row = text.split(f"<code>{reg['registration_id']}</code>", 1)[1].split("</tr>", 1)[0]
    assert page.term("numbers_withheld", "uk") in row and f"clinical_input.dentition_stage.{key}=null" in row
    assert not any(f"<code>{f}</code>" in row for f in numbers)
    case_g, _ = germ
    g = rebuild(case_g)
    low = reg_of(g, GERM, "lower")
    text = page.render(g, actor=CLINICIAN, params=TEST)
    row = text.split(f"<code>{low['registration_id']}</code>", 1)[1].split("</tr>", 1)[0]
    residuals = row.split(page.term("page_tooth_residuals", "uk"), 1)[1].split("<br>", 1)[0]
    assert not any(f"<code>{f}</code>" in residuals for f in (41, 42, 43, 44, 45, 47))
    assert "<code>31</code>" in residuals


def test_a_registration_resting_on_numbers_nobody_may_use_compares_none(fused):
    """Finding 2 and gaps X1, X7, X21, X22: a fusion a contradiction withholds, one resting on a result its module
    withholds whole, one with no scan result of the case, and the stage or the age missing at either study - each
    compares nothing (identity and common teeth not assessed), and its numbers are in no tooth map."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    rid, seg, ana = reg["registration_id"], reg["pairing"]["scan_result"], reg["pairing"]["cbct_result"]

    def check(edit, codes):
        d = copy.deepcopy(doc)
        edit(d)
        by, _, derived = _derived(d)
        mine = by[rid]
        assert mine["identity"] == "not_assessed", codes
        ident = next(c for c in mine["checks"] if c["check"] == "identity")
        common = next(c for c in mine["checks"] if c["check"] == "common_teeth")
        assert ident["codes"] == codes and (common["state"], common["codes"]) == ("not_assessed", codes)
        assert not any(g["registration_id"] == rid for x in derived["tooth_map"] for g in x["registrations"])

    for result in (reg["result_id"], seg, ana):
        check(lambda d, r=result: _contradiction(d, ["clinical_input", r], "result"),
              [f"contradiction=c{len(doc['contradictions']) + 1}"])
        check(lambda d, r=result: next(x for x in d["module_results"] if x["result_id"] == r).update(
            whole_result_blocked=True), [f"withheld_by_module={result}"])
    for name, study in (("dentition_stage", STUDY["right"]), ("age_at_study", STUDY["right"]),
                        ("dentition_stage", CT), ("age_at_study", CT)):
        check(lambda d, n=name, k=study: d["clinical_input"][n].update({k: None}), [f"clinical_input.{name}.{study}=null"])
    d = copy.deepcopy(doc)
    reg_of(d, "right", "lower")["pairing"]["scan_result"] = None
    assert registration.identity(d, reg_of(d, "right", "lower")) == (None, ["scan_result=null"])
    assert registration.numbers_withheld(doc, reg) == []


def test_the_contradictions_of_a_registration_come_only_from_numbers_that_may_be_used(fused):
    """Finding 2: a contradiction of the clinician's declarations that withholds the scan's result (dental-seg numbers
    a mixed dentition as permanent) leaves its registrations without tooth contradictions; found from what was
    observed, so the builder and the parser find the same (Д-23)."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "other", "lower")
    mine = lambda found: [c for c in found if f"registration={reg['registration_id']}" in c["codes"]]  # noqa: E731
    assert [c["topic"] for c in mine(doc["contradictions"])] == ["tooth_presence", "tooth_presence"]
    d = copy.deepcopy(doc)
    d["clinical_input"]["dentition_stage"][STUDY["other"]] = {"value": "mixed", "declared_by": "clinician"}
    found = capabilities.contradictions(d)
    assert any(c["topic"] == "dentition_stage" and reg["pairing"]["scan_result"] in c["sources"] for c in found)
    assert mine(found) == []
    d["contradictions"] = found
    assert capabilities.contradictions(d) == found          # the stored contradictions change nothing of them
    d = copy.deepcopy(doc)                                  # nor are they found without the visit's stage
    d["clinical_input"]["dentition_stage"][STUDY["other"]] = None
    assert mine(registration.contradictions(d, frozenset())) == []


def test_without_its_crown_fit_assessed_the_identity_is_not(fused):
    """Д-31 (brief 4.3: the crown fit is one of the identity's cross-checks): with its bounds unset the identity is
    not assessed and the pair waits for the clinician; with them set and passed it is assessed; a difference found is
    a difference either way."""
    case_dir, _ = fused
    shipped = rebuild(case_dir, P.load())
    low = reg_of(shipped, "right", "lower")
    ident = next(c for c in low["checks"] if c["check"] == "identity")
    assert (ident["state"], ident["codes"]) == ("not_assessed", ["residual_not_assessed"])
    assert checks(low)["residual"] == "not_assessed" and low["identity"] == "not_assessed"
    x = link(shipped, f"scan:{STUDY['right']}:lower")
    assert (x["path"], x["reasons"]) == ([], ["awaiting_clinician"])
    assert reg_of(shipped, "other", "lower")["identity"] == "pair_inconsistent"
    assert reg_of(rebuild(case_dir), "right", "lower")["identity"] == "consistent"       # the test bounds: passed


def test_every_registration_of_a_pair_is_weighed_and_a_cbct_contradiction_stops_its_pairs(fused):
    """Gaps X2, X23, X35: a contradiction withholding the CBCT's analysis stops each of its pairs; a jaw's link names
    the worst identity of every registration of its pair, not the best edge's; a flagged document that names no jaw
    flags every jaw of its scan path (dental-ct's _seg_flags_jaw)."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    d = copy.deepcopy(doc)
    _contradiction(d, ["clinical_input", reg["pairing"]["cbct_result"]], "numbers")
    assert registration._stopped_by_contradiction(d, reg_of(d, "right", "lower"))
    d = copy.deepcopy(doc)
    a = reg["result_id"]
    b = "dental-ct:99"
    fus = next(r for r in d["module_results"] if r["result_id"] == a)
    d["module_results"].append(dict(copy.deepcopy(fus), result_id=b, observations=dict(fus["observations"],
                                                                                         jaws=["lower"])))
    nb = copy.deepcopy(reg)
    nb.update(registration_id=f"{b}:lower", result_id=b, transform_id=f"t-{b}:lower")
    nb["module_values"]["scan_teeth"] = nb["module_values"]["scan_teeth"] + [48]      # the CBCT lacks 48
    d["registrations"].append(nb)
    edge = copy.deepcopy(next(t for t in d["transforms"] if t["registration_id"] == reg["registration_id"]))
    edge.update(transform_id=f"t-{b}:lower", registration_id=f"{b}:lower",
                source={"result_id": b, "pointer": "/lower/transform_scan_to_cbct"})
    d["transforms"].append(edge)
    d["contradictions"] = []
    by, links, _ = _derived(d)
    assert by[reg["registration_id"]]["identity"] == "consistent" and by[f"{b}:lower"]["identity"] == "pair_inconsistent"
    x = links[f"scan:{STUDY['right']}:lower"]
    assert (x["identity"], x["path"]) == ("pair_inconsistent", []) and "pair_inconsistent" in x["reasons"]


def test_a_flagged_document_that_names_no_jaw_flags_every_jaw_of_its_scan_path(fused, tmp_path):
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    fusion = next(r for r in doc["module_results"] if r["result_id"] == reg_of(doc, "right", "lower")["result_id"])
    path = case_dir / fusion["path"]
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = data["scan_inputs"][0]
    upper = next(x for x in entry["documents"] if x["jaw"] == "upper")
    upper.update(jaw=None, seg_possibly_mirrored=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    again = rebuild(case_dir)
    assert reg_of(again, "right", "lower")["module_values"]["seg_possibly_mirrored"] is True


def test_the_merge_says_no_tooth_is_registered_when_the_placed_jaws_hold_none(fov):
    """Finding 5: every placed jaw with none of its teeth placed, and no other jaw waiting - the merge is not shown,
    and says why; each jaw's scan stays placed whole at its link's level (here geometric, Д-39)."""
    case_dir, _ = fov
    d = rebuild(case_dir, LOOSE)
    for reg in d["registrations"]:
        for t in reg["teeth"]:
            t["flags"] = ["crown_fit"]
    registration.apply(d, LOOSE)
    validation_of = {(v["module"], v["module_version"]): v["state"] for v in d["validation"]}
    merged = next(o for o in capabilities.assess(d, validation_of) if o["output_id"] == "roots_bone_merged_with_crowns")
    assert (merged["assessment"], merged["reason"]) == ("not_assessed", "no_tooth_registered")
    assert sorted(c for c in merged["codes"] if c.endswith(":teeth_placed=0")) == sorted(
        f"registration={r['registration_id']}:teeth_placed=0" for r in d["registrations"] if r["jaw"] == "lower")
    assert all(link(d, f"scan:{STUDY[v]}:lower")["level"] == "geometric" for v in FOV)



# --------------------------------------------- the check of the second re-check's fixes (findings 1-7, Д-34…Д-40)
def _validation_of(d: dict) -> dict:
    return {(v["module"], v["module_version"]): v["state"] for v in d["validation"]}


def _output(d: dict, output_id: str) -> dict:
    return next(o for o in capabilities.assess(d, _validation_of(d)) if o["output_id"] == output_id)


def _row(text: str, rid: str) -> str:
    return text.split(f"<code>{rid}</code>", 1)[1].split("</tr>", 1)[0]


def test_the_checks_of_a_registration_whose_numbers_are_withheld_name_no_tooth(fused, tmp_path):
    """Finding 1 (Д-34): a tooth dental-ct's scan-frame file leaves out - with the scan visit's stage the arithmetic
    names it; without it the arithmetic counts it, and the page row shows no number."""
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    f = next(t["fdi"] for t in reg["teeth"] if not t["reasons"])
    sf = next(r for r in doc["module_results"] if r["result_id"] == reg["pairing"]["scan_frame_result"])
    data = json.loads((case_dir / sf["path"]).read_text(encoding="utf-8"))
    del data["teeth"][str(f)]
    (case_dir / sf["path"]).write_text(json.dumps(data), encoding="utf-8")
    doc = rebuild(case_dir)
    named = next(c for c in reg_of(doc, "right", "lower")["checks"] if c["check"] == "arithmetic")
    assert named["codes"] == [f"tooth={f}:not_checked"]
    key = STUDY["right"]
    d = copy.deepcopy(doc)
    d["clinical_input"]["dentition_stage"][key] = None
    d["contradictions"] = capabilities.contradictions(d)
    registration.apply(d, TEST)
    d["outputs"] = capabilities.assess(d, _validation_of(d))
    d["null_reasons"][f"/clinical_input/dentition_stage/{key}"] = {"reason": "awaiting_clinician"}
    assert case.problems(d, params=TEST) == []
    r = reg_of(d, "right", "lower")
    counted = next(c for c in r["checks"] if c["check"] == "arithmetic")
    assert (counted["state"], counted["codes"]) == ("failed", ["teeth_not_checked=1"])
    row = _row(page.render(d, actor=CLINICIAN, params=TEST), r["registration_id"])
    assert page.term("numbers_withheld", "uk") in row and "tooth=" not in row
    assert not any(f"<code>{t['fdi']}</code>" in row for t in r["teeth"])


def test_a_side_contradiction_is_found_whatever_withholds_the_numbers(fused):
    """Finding 2 (Д-35): the mirrored visit's side contradiction rests on the modules' verdicts on the side, never on a
    number - found while a declaration contradiction, the module or a missing declaration withholds its numbers; its
    tooth contradictions are not, nor those of another visit whose result its module withholds whole (gap MU6)."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "mirrored", "lower")
    mine = lambda found: sorted({c["topic"] for c in found if f"registration={reg['registration_id']}" in c["codes"]})  # noqa: E731
    assert mine(doc["contradictions"]) == ["laterality", "tooth_presence"]
    d = copy.deepcopy(doc)                          # dental-seg numbers a dentition the clinician declares mixed
    d["clinical_input"]["dentition_stage"][STUDY["mirrored"]] = {"value": "mixed", "declared_by": "clinician"}
    found = capabilities.contradictions(d)
    assert any(c["topic"] == "dentition_stage" and reg["pairing"]["scan_result"] in c["sources"] for c in found)
    assert mine(found) == ["laterality"]
    d["contradictions"] = found
    assert capabilities.contradictions(d) == found
    for result in (reg["pairing"]["cbct_result"], reg["pairing"]["scan_result"]):   # withheld whole by its module
        d = copy.deepcopy(doc)
        next(r for r in d["module_results"] if r["result_id"] == result)["whole_result_blocked"] = True
        assert mine(capabilities.contradictions(d)) == ["laterality"], result
    d = copy.deepcopy(doc)                          # no age declared at the visit
    d["clinical_input"]["age_at_study"][STUDY["mirrored"]] = None
    assert mine(capabilities.contradictions(d)) == ["laterality"]
    other = reg_of(doc, "other", "lower")
    assert any(f"registration={other['registration_id']}" in c["codes"] for c in doc["contradictions"])
    d = copy.deepcopy(doc)
    next(r for r in d["module_results"] if r["result_id"] == other["pairing"]["scan_result"])["whole_result_blocked"] = True
    assert not any(f"registration={other['registration_id']}" in c["codes"] for c in capabilities.contradictions(d))


def test_a_jaw_dental_ct_could_not_register_is_a_cause_when_its_fusion_is_withheld_whole(fused, tmp_path):
    """Finding 3 (Д-36): dental-ct writes an error for the only jaw of a visit, and so withholds its fusion whole;
    that the jaw did not register is its own verdict and uses no number - a cause, as for one jaw of two - while its
    numbers stay withheld: the common teeth are not counted, the page shows none (gap MU7, the module); without the
    visit's stage the identity is not assessed."""
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    reg = reg_of(doc, "lower_only", "lower")
    fusion = next(r for r in doc["module_results"] if r["result_id"] == reg["result_id"])
    path = case_dir / fusion["path"]
    data = json.loads(path.read_text(encoding="utf-8"))
    data["lower"] = {**{k: data["lower"][k] for k in ("jaw", "scan_teeth", "cbct_teeth", "initial")},
                     "error": "registration failed (planted)"}           # dental-ct's own shape for a failed jaw
    path.write_text(json.dumps(data), encoding="utf-8")
    again = rebuild(case_dir)
    assert case.problems(again, params=TEST) == []
    r = reg_of(again, "lower_only", "lower")
    assert next(x for x in again["module_results"] if x["result_id"] == r["result_id"])["whole_result_blocked"]
    assert r["module_values"]["registered"] is False and r["identity"] == "pair_inconsistent"
    got = {c["check"]: c for c in r["checks"]}
    assert (got["identity"]["state"], got["identity"]["codes"]) == ("failed", ["jaw_not_registered"])
    assert got["common_teeth"]["codes"] == ["registered=false", f"withheld_by_module={r['result_id']}"]
    row = _row(page.render(again, actor=CLINICIAN, params=TEST), r["registration_id"])
    assert page.term("numbers_withheld", "uk") in row and f"<code>withheld_by_module={r['result_id']}</code>" in row
    assert not any(f"<code>{t['fdi']}</code>" in row for t in r["teeth"])
    d = copy.deepcopy(again)
    d["clinical_input"]["dentition_stage"][STUDY["lower_only"]] = None
    assert registration.identity(d, reg_of(d, "lower_only", "lower")) == (
        None, [f"clinical_input.dentition_stage.{STUDY['lower_only']}=null"])
    ana, seg = r["pairing"]["cbct_result"], r["pairing"]["scan_result"]
    d = copy.deepcopy(again)                        # gap N1: the module withholds the analysis it rests on
    next(x for x in d["module_results"] if x["result_id"] == ana)["whole_result_blocked"] = True
    assert registration.identity(d, reg_of(d, "lower_only", "lower")) == (None, [f"withheld_by_module={ana}"])
    d = copy.deepcopy(again)                        # and a contradiction withholds the scan's result
    _contradiction(d, ["clinical_input", seg], "result")
    assert registration.identity(d, reg_of(d, "lower_only", "lower")) == (
        None, [f"contradiction={d['contradictions'][-1]['contradiction_id']}"])
    d = copy.deepcopy(again)                        # the last check's nit 4: it holds no tooth, nothing of the map
    d["contradictions"] = []
    registration.apply(d, TEST)
    inv = _output(d, "teeth_inventory_across_modalities")
    assert r["teeth"] == [] and not any(r["registration_id"] in c for c in inv["platform_blocks"])
    assert "numbers_withheld" not in inv["notices"]
    for variant, found in (("lower_only", 0), ("right", 1)):     # the targeted re-check's finding 1 (Д-43, Д-45)
        x = copy.deepcopy(again)        # dental-seg's own sign on the scan: a contradiction only of a registered pair
        g = reg_of(x, variant, "lower")
        next(m for m in x["module_results"] if m["result_id"] == g["pairing"]["scan_result"])["observations"][
            "mirror_flags"] = ["possibly_mirrored"]
        assert len([c for c in capabilities.contradictions(x) if c["topic"] == "laterality"
                    and f"registration={g['registration_id']}" in c["codes"]]) == found, variant


def test_the_page_shows_no_number_of_a_registration_a_contradiction_withholds(fused):
    """Gap MU7 (Д-32): a declaration contradiction withholds the scan's result (dental-seg numbers a dentition the
    clinician declares mixed): the page shows how many teeth and why, and no number."""
    case_dir, _ = fused
    m = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
    m["clinical_input"]["dentition_stage"][STUDY["other"]] = {"value": "mixed", "declared_by": "clinician"}
    doc = build.build(m, case_dir, params=TEST)
    assert case.problems(doc, params=TEST) == []
    reg = reg_of(doc, "other", "lower")
    held = registration.numbers_withheld(doc, reg)
    assert held and all(c.startswith("contradiction=") for c in held)
    row = _row(page.render(doc, actor=CLINICIAN, params=TEST), reg["registration_id"])
    assert page.term("numbers_withheld", "uk") in row and all(f"<code>{c}</code>" in row for c in held)
    assert not any(f"<code>{t['fdi']}</code>" in row for t in reg["teeth"]) and "tooth=" not in row


def test_the_tooth_map_and_the_inventory_say_which_registrations_are_not_placed(fused):
    """Finding 4 (Д-37): a tooth a registration carries is «суміщено»; where its jaw's link is not placed through the
    registration - with the shipped parameters, every pair waits for the clinician (Д-31) - the page's tooth map
    says «не розміщено в 3D» with the link's reasons, and the inventory lists the registration with them."""
    case_dir, _ = fused
    for params in (P.load(), TEST):
        doc = rebuild(case_dir, params)
        drawn = {r["registration_id"] for r in doc["registrations"]
                 if (link(doc, f"scan:{r['scan_study']}:{r['jaw']}")["path"] or [None])[0] == r["transform_id"]}
        assert (drawn == set()) == (params is not TEST)
        text = page.render(doc, actor=CLINICIAN, params=params)
        tm = text.split(page.term("page_tooth_map", "uk"), 1)[1].split("</table>", 1)[0]
        entries = [(g["registration_id"], g["state"]) for x in doc["tooth_map"] for g in x["registrations"]]
        assert entries and tm.count(page.term("tooth_state_placed", "uk")) >= sum(s == "placed" for _, s in entries)
        for rid in {e for e, _ in entries}:
            r = next(x for x in doc["registrations"] if x["registration_id"] == rid)
            reasons = link(doc, f"scan:{r['scan_study']}:{r['jaw']}")["reasons"]
            for cell in tm.split(f"<code>{rid}</code> ")[1:]:
                mark = cell.split("<br>", 1)[0].split("</td>", 1)[0]
                assert (page.term("page_not_placed", "uk") in mark) == (rid not in drawn), (rid, mark)
                assert rid in drawn or all(page.term("link_reason_" + w, "uk") in mark for w in reasons), (rid, mark)
        d = copy.deepcopy(doc)
        d["contradictions"] = []        # the inventory without the contradictions of the other and mirrored visits
        registration.apply(d, params)
        inv = _output(d, "teeth_inventory_across_modalities")
        assert inv["assessment"] == "available" and "numbers_withheld" not in inv["notices"]
        for r in d["registrations"]:
            if r["pairing"]["scan_result"] not in inv["sources"]:
                continue
            x = link(d, f"scan:{r['scan_study']}:{r['jaw']}")
            mine = [c for c in inv["platform_blocks"] if c.startswith(f"registration={r['registration_id']}:")]
            if x["path"] and x["path"][0] == r["transform_id"]:
                assert mine == [], mine
            elif not x["path"]:
                assert mine == [f"registration={r['registration_id']}:link={w}" for w in x["reasons"]] != []


def test_the_inventory_names_what_the_tooth_map_leaves_out(fused):
    """Findings 7 and MU2 (Д-38, Д-37): without the CBCT's age, with its analysis withheld whole by its module or by a
    contradiction, and for a registration with no analysis of the case, the inventory names what the tooth map leaves
    out, with «номери зубів не показано»."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    ana = next(r["result_id"] for r in doc["module_results"] if r["kind"] == "cbct_analysis")

    def inventory(edit) -> tuple[dict, dict]:
        d = copy.deepcopy(doc)
        d["contradictions"] = []
        edit(d)
        registration.apply(d, TEST)
        return _output(d, "teeth_inventory_across_modalities"), d

    inv, _ = inventory(lambda d: None)
    assert inv["assessment"] == "available" and "numbers_withheld" not in inv["notices"]
    assert not any(c.startswith(("clinical_input.", "contradiction=", "withheld_by_module=")) for c in inv["platform_blocks"])
    inv, d = inventory(lambda d: d["clinical_input"]["age_at_study"].update({CT: None}))
    code = f"clinical_input.age_at_study.{CT}=null"
    assert code in inv["platform_blocks"] and "numbers_withheld" in inv["notices"]
    regs = [r for r in d["registrations"] if r["pairing"]["scan_result"] in inv["sources"]]
    assert regs and all(f"registration={r['registration_id']}:{code}" in inv["platform_blocks"] for r in regs)
    assert not any(ana in x["held_by"] or x["registrations"] for x in d["tooth_map"])
    inv, _ = inventory(lambda d: next(r for r in d["module_results"] if r["result_id"] == ana).update(
        whole_result_blocked=True))
    assert f"withheld_by_module={ana}" in inv["platform_blocks"] and "numbers_withheld" in inv["notices"]
    inv, _ = inventory(lambda d: _contradiction(d, ["clinical_input", ana], "result"))
    assert inv["assessment"] == "available" and "contradiction=c1" in inv["platform_blocks"]
    assert "numbers_withheld" in inv["notices"]
    rid = reg_of(doc, "right", "lower")["registration_id"]
    inv, d = inventory(lambda d: reg_of(d, "right", "lower")["pairing"].update(cbct_result=None))
    assert registration.numbers_withheld(d, reg_of(d, "right", "lower")) == ["cbct_result=null"]
    assert [c for c in inv["platform_blocks"] if ":link=" not in c] == [f"registration={rid}:cbct_result=null"]
    assert "numbers_withheld" in inv["notices"]
    assert not any(g["registration_id"] == rid for x in d["tooth_map"] for g in x["registrations"])
    assert reg_of(d, "right", "lower")["identity"] == "not_assessed"


def test_a_merge_with_nothing_placed_takes_the_first_reason_that_holds(fov):
    """Finding 5 and MU8 (Д-39): one jaw placed with teeth makes the merge, the toothless one listed; a toothless jaw
    beside a pair that waits for the clinician gives `awaiting_clinician`; jaws placed with no tooth alone give
    `no_tooth_registered`, each with its level below geometric."""
    case_dir, _ = fov

    def flag(d: dict, variant: str) -> None:
        for t in reg_of(d, variant, "lower")["teeth"]:
            t["flags"] = ["crown_fit"]

    def merge(d: dict, params) -> dict:
        registration.apply(d, params)
        return _output(d, "roots_bone_merged_with_crowns")

    d = rebuild(case_dir, LOOSE)
    flag(d, "moved")
    m = merge(d, LOOSE)
    moved = reg_of(d, "moved", "lower")["registration_id"]
    assert m["assessment"] == "available" and f"registration={moved}:teeth_placed=0" in m["platform_blocks"]
    d = rebuild(case_dir, LOOSE)
    flag(d, "right")
    reg_of(d, "moved", "lower")["module_values"]["handedness"] = "undetermined"     # its side waits for the clinician
    m = merge(d, LOOSE)
    assert (m["assessment"], m["reason"]) == ("not_assessed", "awaiting_clinician")
    assert f"registration={reg_of(d, 'right', 'lower')['registration_id']}:teeth_placed=0" in m["codes"]
    no_gap = P.Params.for_test(scan_cbct_crown_fit_median_mm=0.5, scan_cbct_crown_fit_p95_mm=3.0,
                               cycle_closure_mm=0.01, max_layer_age_days=30)      # the time check not assessed
    d = rebuild(case_dir, no_gap)
    for v in FOV:
        flag(d, v)
    m = merge(d, no_gap)
    assert (m["assessment"], m["reason"]) == ("not_assessed", "no_tooth_registered")
    for v in FOV:
        rid = reg_of(d, v, "lower")["registration_id"]
        assert link(d, f"scan:{STUDY[v]}:lower")["level"] == "approximate"
        assert {f"registration={rid}:teeth_placed=0", f"registration={rid}:level=approximate"} <= set(m["codes"])


def test_a_crown_fit_assessed_in_part_leaves_the_identity_not_assessed(fused):
    """Gaps MU4 and MU5 (Д-31): one bound set and the other not, or a crown fit written without its p95 - the residual
    and the identity are not assessed, and the pair waits for the clinician."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    rid = reg_of(doc, "right", "lower")["registration_id"]
    jaw_link = f"scan:{STUDY['right']}:lower"
    assert _derived(doc)[1][jaw_link]["path"] != []
    for bound, unset in (("scan_cbct_crown_fit_median_mm", "scan_cbct_crown_fit_p95_mm"),
                         ("scan_cbct_crown_fit_p95_mm", "scan_cbct_crown_fit_median_mm")):
        params = P.Params.for_test(**{bound: 3.0}, cycle_closure_mm=0.01, max_layer_age_days=30,
                                   scan_cbct_max_gap_days=30)
        by, links, _ = _derived(doc, params)
        got = {c["check"]: c for c in by[rid]["checks"]}
        assert (got["residual"]["state"], got["residual"]["codes"]) == ("not_assessed", [f"param_not_set:{unset}"])
        assert (got["identity"]["state"], got["identity"]["codes"]) == ("not_assessed", ["residual_not_assessed"])
        assert links[jaw_link]["path"] == []
    d = copy.deepcopy(doc)
    reg_of(d, "right", "lower")["module_values"]["crown_fit_p95_mm"] = None
    by, links, _ = _derived(d)
    got = {c["check"]: c for c in by[rid]["checks"]}
    assert (got["residual"]["state"], got["residual"]["codes"]) == ("not_assessed", ["no_crown_fit"])
    assert (got["identity"]["state"], got["identity"]["codes"]) == ("not_assessed", ["residual_not_assessed"])
    assert links[jaw_link]["path"] == []



def test_two_codes_of_one_tooth_count_one_tooth():
    """Gap N3 (Д-34): the checks of a registration whose numbers are withheld count the teeth they name, once each."""
    assert registration._counted(["points", "tooth=31:crown_tip:not_in_planner", "tooth=31:apex:not_in_planner",
                                  "tooth=32:not_checked", "tooth=33:not_in_fusion"]) == [
        "points", "teeth_not_checked=1", "teeth_not_in_fusion=1", "teeth_not_in_planner=1"]


def test_a_toothless_jaw_beside_a_merge_shown_carries_its_level_and_notice(fov, tmp_path):
    """The last check's problem 1 (Д-39): the merge shown through one jaw with its teeth, beside a jaw placed with none
    at the approximate level (its arithmetic failed) - the output names that jaw's level, with «наближено»'s notice."""
    case_dir = copy_of(fov, tmp_path)
    doc = rebuild(case_dir, LOOSE)
    moved = reg_of(doc, "moved", "lower")
    sf = next(r for r in doc["module_results"] if r["result_id"] == moved["pairing"]["scan_frame_result"])
    data = json.loads((case_dir / sf["path"]).read_text(encoding="utf-8"))
    tooth = next(k for k in data["teeth"] if int(k) // 10 in (3, 4))
    data["teeth"][tooth]["crown_tip"][0] += 0.05                       # five times the module's own rounding
    (case_dir / sf["path"]).write_text(json.dumps(data), encoding="utf-8")
    d = rebuild(case_dir, LOOSE)
    for t in reg_of(d, "moved", "lower")["teeth"]:          # every crown flagged: the jaw placed with no tooth
        t["flags"] = ["crown_fit"]
    for t in reg_of(d, "right", "lower")["teeth"]:          # the other jaw: no tooth capped below it
        t["flags"], t["limited"] = [], {}
    registration.apply(d, LOOSE)
    assert link(d, f"scan:{STUDY['moved']}:lower")["level"] == "approximate"
    assert link(d, f"scan:{STUDY['right']}:lower")["level"] == "geometric"
    m = _output(d, "roots_bone_merged_with_crowns")
    rid = reg_of(d, "moved", "lower")["registration_id"]
    assert m["assessment"] == "available"
    assert {f"registration={rid}:teeth_placed=0", f"registration={rid}:level=approximate"} <= set(m["platform_blocks"])
    assert not any(":teeth_approximate=" in c for c in m["platform_blocks"])
    assert {"approximate_link", "limits_not_validated"} <= set(m["notices"])


def test_the_merge_names_no_cbct_it_does_not_rest_on(fused):
    """The last check's problem 2 and gap N6 (Д-38): a second CBCT, undeclared and maybe withheld whole by its
    module, none of whose fusions is in the merge - the merge does not name it; the inventory that reads the tooth
    map does."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    for blocked in (False, True):
        d = copy.deepcopy(doc)
        b = dict(copy.deepcopy(ana), result_id="dental-ct:95", study_key="cbct-b", whole_result_blocked=blocked)
        b["laterality"] = dict(b["laterality"], side_confirmed=False)     # the first CBCT stays the patient frame
        d["module_results"].append(b)
        d["studies"].append(dict(next(s for s in d["studies"] if s["study_key"] == CT), study_key="cbct-b",
                                 result_ids=["dental-ct:95"]))
        d["contradictions"] = []
        registration.apply(d, TEST)
        m = _output(d, "roots_bone_merged_with_crowns")
        inv = _output(d, "teeth_inventory_across_modalities")
        assert m["assessment"] == "available" and "numbers_withheld" not in m["notices"]
        assert not any("cbct-b" in c or "dental-ct:95" in c for c in m["platform_blocks"])
        assert "clinical_input.age_at_study.cbct-b=null" in inv["platform_blocks"] and "numbers_withheld" in inv["notices"]
        assert ("withheld_by_module=dental-ct:95" in inv["platform_blocks"]) == blocked


def test_a_side_contradiction_needs_no_analysis_of_the_cbct(fused, tmp_path):
    """The last check's problem 3 (Д-35): the CBCT's analysis refused - the mirrored visit's side contradiction is
    found from dental-seg's result and dental-ct's fusion, and withholds the inventory."""
    case_dir = copy_of(fused, tmp_path)
    doc = rebuild(case_dir)
    ana = next(r for r in doc["module_results"] if r["kind"] == "cbct_analysis")
    (case_dir / ana["path"]).write_text("not a module file\n", encoding="utf-8")
    again = rebuild(case_dir)
    assert case.problems(again, params=TEST) == []
    r = reg_of(again, "mirrored", "lower")
    assert r["pairing"]["cbct_result"] is None and r["side"] == "laterality_conflict"
    lat = [c for c in again["contradictions"]
           if c["topic"] == "laterality" and f"registration={r['registration_id']}" in c["codes"]]
    assert len(lat) == 1 and lat[0]["sources"] == sorted({r["pairing"]["scan_result"], r["result_id"]})
    assert not any(c["topic"].startswith("tooth_") for c in again["contradictions"])     # no number compared
    inv = next(o for o in again["outputs"] if o["output_id"] == "teeth_inventory_across_modalities")
    assert (inv["assessment"], inv["reason"]) == ("not_assessed", "contradiction_unresolved")


def test_a_registration_whose_jaw_another_places_says_so(fused):
    """Gaps N5 and N8 (Д-37): two registrations of one jaw, the jaw placed through the geometric one - the page's tooth
    map marks the other's teeth «не розміщено в 3D», and the inventory names it `placed_by_another_registration`."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    best = reg_of(doc, "right", "lower")
    reg = copy.deepcopy(best)
    edge = copy.deepcopy(next(t for t in doc["transforms"] if t["registration_id"] == best["registration_id"]))
    edge.update(transform_id="t-dental-ct:94:lower", registration_id="dental-ct:94:lower")
    reg.update(registration_id="dental-ct:94:lower", transform_id="t-dental-ct:94:lower")
    reg["module_values"]["document"] = dict(reg["module_values"]["document"], status="auto")
    doc["registrations"].append(reg)
    doc["transforms"].append(edge)
    doc["contradictions"] = []
    registration.apply(doc, TEST)
    assert link(doc, f"scan:{STUDY['right']}:lower")["path"] == [best["transform_id"]]
    inv = _output(doc, "teeth_inventory_across_modalities")
    assert "registration=dental-ct:94:lower:link=placed_by_another_registration" in inv["platform_blocks"]
    assert not any(c.startswith(f"registration={best['registration_id']}:") for c in inv["platform_blocks"])
    text = "".join(page._phase2(doc, lambda k: page.term(k, "uk"), "uk", None, TEST))
    tm = text.split(page.term("page_tooth_map", "uk"), 1)[1].split("</table>", 1)[0]
    cells = lambda rid: [c.split("<br>", 1)[0].split("</td>", 1)[0]  # noqa: E731
                         for c in tm.split(f"<code>{rid}</code> ")[1:]]
    assert cells("dental-ct:94:lower") and all(
        page.term("page_not_placed", "uk") in c and "<code>placed_by_another_registration</code>" in c
        for c in cells("dental-ct:94:lower"))
    assert cells(best["registration_id"]) and not any(
        page.term("page_not_placed", "uk") in c for c in cells(best["registration_id"]))



def test_a_toothless_geometric_jaw_counts_for_the_merges_notices(fov):
    """The targeted re-check's M1 (Д-41): the merge shown through a jaw placed approximate with its teeth (its scan's
    document nobody reviewed), beside a jaw placed geometric with none - «межі не валідовано» comes from the latter."""
    case_dir, _ = fov
    d = rebuild(case_dir, LOOSE)
    for t in reg_of(d, "moved", "lower")["teeth"]:
        t["flags"] = ["crown_fit"]
    right = reg_of(d, "right", "lower")
    right["module_values"]["document"] = dict(right["module_values"]["document"], status="auto")
    registration.apply(d, LOOSE)
    assert link(d, f"scan:{STUDY['right']}:lower")["level"] == "approximate"
    assert link(d, f"scan:{STUDY['moved']}:lower")["level"] == "geometric"
    m = _output(d, "roots_bone_merged_with_crowns")
    rid = reg_of(d, "moved", "lower")["registration_id"]
    assert m["assessment"] == "available" and f"registration={rid}:teeth_placed=0" in m["platform_blocks"]
    assert {"approximate_link", "limits_not_validated"} <= set(m["notices"])


def test_the_inventory_lists_a_registration_whose_teeth_are_all_not_registered(fused):
    """The targeted re-check's M2 (Д-44): a registration that holds teeth, every one «не суміщено», is in the tooth map,
    and so in the inventory's codes while its jaw is not placed; only one that holds no tooth is nothing of the map."""
    case_dir, _ = fused
    d = rebuild(case_dir, P.load())
    r = reg_of(d, "right", "lower")
    for t in r["teeth"]:
        t["flags"] = ["crown_fit"]
    d["contradictions"] = []
    registration.apply(d, P.load())
    assert r["teeth"] and all(t["state"] == "not_registered" for t in r["teeth"])
    assert any(g["registration_id"] == r["registration_id"] for x in d["tooth_map"] for g in x["registrations"])
    inv = _output(d, "teeth_inventory_across_modalities")
    assert f"registration={r['registration_id']}:link=awaiting_clinician" in inv["platform_blocks"]


def test_an_analysis_its_module_withholds_arbitrates_no_side(fused):
    """Found by the final run of the breakages (Д-29): the module withholds the CBCT's analysis whole - its side,
    confirmed by its own module or not, arbitrates nothing: the registration's side check fails
    (`analysis_withheld_by_module`) and its side is never `agrees`. Its numbers being withheld too (Д-32), no link
    showed the difference, and no test held it."""
    case_dir, _ = fused
    doc = rebuild(case_dir)
    reg = reg_of(doc, "right", "lower")
    assert reg["side"] == "agrees"
    d = copy.deepcopy(doc)
    ana = next(r for r in d["module_results"] if r["result_id"] == reg["pairing"]["cbct_result"])
    assert (ana["laterality"] or {}).get("side_confirmed") is True
    ana["whole_result_blocked"] = True
    by, _, _ = _derived(d)
    got = {c["check"]: c for c in by[reg["registration_id"]]["checks"]}
    assert (got["cbct_side"]["state"], got["cbct_side"]["codes"]) == ("failed", ["analysis_withheld_by_module"])
    assert by[reg["registration_id"]]["side"] == "laterality_not_cross_checked"
