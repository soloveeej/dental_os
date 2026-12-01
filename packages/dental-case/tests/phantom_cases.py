"""The phase 2 phantom cases, shared by the tests that need dental-ct's real fusion (test_registration.py, and the
review layer's tests of phase 3): `scripts/make_phantom_scans.py` makes dental-ct's phantom and scans of it; the
orchestrator runs the real `dentalct analyze` on them. The fixtures are registered once, in conftest.py, so that each
session-wide case is made once. Every parameter a check needs is set here (status `test`): the shipped file sets
none."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from dentalcase import build, declare, intake, manifest, orchestrate, params as P, roles

PACKAGE = Path(__file__).resolve().parents[1]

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


def _orchestrator_sha256() -> str:
    """What a kept case's runs depend on beside the made scans: the orchestrator's code (its commands and what a step
    keeps)."""
    return hashlib.sha256(Path(orchestrate.__file__).read_bytes()).hexdigest()


def _run_case(tmp_path_factory, name: str, make) -> tuple[Path, dict]:
    """A case made by `make(root)` and run by the orchestrator with the real modules - or, with the cache, a copy
    of the one made before by this very orchestrator (`made_by.json`), built again by the code under test; a kept
    case of another orchestrator is made anew."""
    root = tmp_path_factory.mktemp(name)
    kept = Path(CACHE) / name if CACHE else None
    if kept is not None and (kept / "case").is_dir():
        made_by = kept / "made_by.json"
        if made_by.is_file() and json.loads(made_by.read_text(encoding="utf-8")).get(
                "orchestrate_sha256") == _orchestrator_sha256():
            shutil.copytree(kept / "case", root / "case", symlinks=True)
            case_dir = root / "case"
            return case_dir, manifest.refresh(case_dir)
        shutil.rmtree(kept)
    case_dir = make(root)
    doc = orchestrate.run(case_dir, CLINICIAN)
    if kept is not None:
        shutil.copytree(case_dir, kept / "case", symlinks=True)
        (kept / "made_by.json").write_text(json.dumps({"orchestrate_sha256": _orchestrator_sha256()}),
                                           encoding="utf-8")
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
