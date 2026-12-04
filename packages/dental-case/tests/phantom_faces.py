"""The phase 4 phantom faces, shared by the tests of the face scan (test_faces.py and the others that need one).

dental-face's synthetic head - a parametric surface, not a person's face - shows through its mouth the teeth of
dental-ct's phantom scan (`scripts/make_phantom_scans.py`: the `right` visit's upper jaw), under a similarity the
head's `made.json` records. Everything is made by the modules' own commands: `dentalface phantom` writes and imports
the three states, `dentalface register-teeth` and `register-states` register them. The heads (one folder each under
`faces/`):

- `right`: the head as it is (surface noise 0.05 mm), registered with the right scan, with the `wide` scan (another
  arch form: the teeth of another anatomy), with the `other` visit's scan (the same arch with two teeth missing -
  another anatomy a surface fit does not tell apart: the review of phase 4, R4-01) and between its states; and once
  more with the right scan from the files as they are, which no software aligned (`unaligned`: a registration that
  does not hold, written with its reason);
- `declared`: the same three files imported again, a clinician declaring the scanner's passport calibration and the
  file's unit;
- `scaled`: the files exported at 1.05 units per millimetre; `cm`: in centimetres;
- `mirrored`: the retractor file a mirror image.

`face_case` is a copy of the fused phase 2 case (the CBCT and its scan visits, run by the real dental-ct) with the
`right` head brought in through the intake; `add_faces` brings any head's files into any case. Every parameter is a
test value set here: the shipped file sets none.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from dentalcase import declare, frames as FR, intake, manifest, orchestrate, params as P

from phantom_cases import CLINICIAN, STUDY, copy_of

PACKAGE = Path(__file__).resolve().parents[1]
CACHE = os.environ.get("DENTAL_CASE_PHASE2_CACHE")
BIN = Path(sys.executable).parent
STATES = ("retractor", "rest", "smile")
HEADS = {"right": [], "scaled": ["--scale", "1.05"], "cm": ["--scale", "0.1"], "mirrored": ["--mirrored"]}
NOISE = "0.05"              # test data: the standard deviation of the surface points, in millimetres
WIDE = "scan-wide"          # the study of the wider arch's scan visit
PHASE2 = {"scan_cbct_crown_fit_median_mm": 0.5, "scan_cbct_crown_fit_p95_mm": 1.0, "cycle_closure_mm": 0.01,
          "max_layer_age_days": 30, "scan_cbct_max_gap_days": 30}
# test values only (docs/phase4.md): bounds the right head's fit with the teeth is within and the wider arch's is not
FACE = {"face_scale_tolerance": 0.01, "face_teeth_fit_median_mm": 0.1, "face_teeth_fit_p95_mm": 0.3,
        "face_states_fit_median_mm": 0.15, "face_states_fit_p95_mm": 0.5, "face_fit_min_used_fraction": 0.95,
        "face_fit_min_stability": 0.2, "face_region_max_share": 0.2, "face_scan_max_gap_days": 30,
        "face_states_max_gap_days": 30, "face_mirror_max_cost_ratio": 0.8}
FACE_TEST = P.Params.for_test(**PHASE2, **FACE)
# and with a floor a forehead's fit clears (measured on the synthetic head: its stability is 0.01-0.1)
FACE_SLIDING = P.Params.for_test(**PHASE2, **{**FACE, "face_fit_min_stability": 0.005})
VERSION = 7                 # of this file's heads: a kept folder of another version is made anew


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _run(*args) -> None:
    proc = subprocess.run([str(BIN / "dentalface"), *map(str, args)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"dentalface {args[0]} failed: {proc.stdout[-300:]}{proc.stderr[-300:]}")


def _rebound(pairs: Path, out: Path, move=None, **changes) -> Path:
    """The picked pairs bound to another fixed file; `move`: a 4×4 that takes the fixed points into that file's
    frame (the same points of the anatomy, picked on a scan that lies elsewhere)."""
    doc = json.loads(pairs.read_text(encoding="utf-8"))
    doc.update(changes)
    if move is not None:
        for pair in doc["pairs"]:
            pair["fixed"] = list(FR.apply(move, pair["fixed"]))
    out.write_text(json.dumps(doc), encoding="utf-8")
    return out


def _make(scans: Path, out: Path) -> None:
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    T = made["variants"]["right"]["true_transform_cbct_to_scan"]
    # the CBCT's frame is LPS: anterior is -y, up is +z; in the scan's frame, the rotation of its transform applied
    anterior, up = [-T[i][1] for i in range(3)], [T[i][2] for i in range(3)]
    mesh = scans / "scans" / "right" / f"{made['variants']['right']['scan_ids']['upper']}.ply"
    wide = scans / "scans" / "wide" / f"{made['variants']['wide']['scan_ids']['upper']}.ply"
    other = scans / "scans" / "other" / f"{made['variants']['other']['scan_ids']['upper']}.ply"
    for name, extra in HEADS.items():
        d = out / name
        _run("phantom", d, "--teeth", mesh, "--anterior", *anterior, "--up", *up, "--case-id", made["patient"],
             "--noise", NOISE, *extra)
        _run("register-teeth", d / "retractor", "--scan", mesh, "--pairs", d / "pairs_teeth.json", "--out",
             d / "teeth")
    right, cm = out / "right", out / "cm"
    for head in (right, cm):            # the centimetre head too: its three states are of one unit (RC4-01)
        for state in ("rest", "smile"):
            _run("register-states", head / state, head / "retractor", "--region", head / "region.json", "--pairs",
                 head / f"pairs_{state}.json", "--out", head / f"to_retractor_{state}")
    # the right head with the scan of another arch form: the picked pairs of the right scan, bound to that file
    _run("register-teeth", right / "retractor", "--scan", wide, "--pairs",
         _rebound(right / "pairs_teeth.json", right / "pairs_wide.json", fixed_sha256=sha(wide)), "--out",
         right / "teeth_wide")
    # the right head with the scan of another anatomy - the same arch, two teeth missing, a visit with a frame of
    # its own: the same points of the anatomy, picked on that scan (the right scan's picks taken into its frame)
    to_other = FR.compose(FR.matrix(made["variants"]["other"]["true_transform_cbct_to_scan"]), FR.inverse(FR.matrix(T)))
    _run("register-teeth", right / "retractor", "--scan", other, "--pairs",
         _rebound(right / "pairs_teeth.json", right / "pairs_other.json", move=to_other, fixed_sha256=sha(other)),
         "--out", right / "teeth_other")
    # the right head with the right scan as the two files are - nothing aligned them: the fit does not hold
    _run("register-teeth", right / "retractor", "--scan", mesh, "--already-aligned", "--out", right / "teeth_unaligned")
    # the same three exported files imported once more, the scanner's passport calibration declared
    # ... and the centimetre head's, declared all the same: a declaration the teeth contradict ten to one (R4-02)
    raw = {"retractor": "retractor.obj", "rest": "rest.ply", "smile": "smile.stl"}
    for head, into in ((right, out / "declared"), (cm, out / "cm_declared")):
        for state in STATES:
            _run("import", head / "raw" / raw[state], "--state", state, "--source", "face_scanner", "--case-id",
                 made["patient"], "--study-id", f"face-{state}", "--synthetic", "--calibration-declared-by",
                 "clinician:clin-01", "--declared-unit", "mm", "--out", into / state)
    (out / "made_by.json").write_text(json.dumps({
        "version": VERSION, "scans_script_sha256": made["script_sha256"],
        "dentalface_sha256": _package_sha256()}), encoding="utf-8")


def _package_sha256() -> str:
    """What the heads depend on beside the scans: dental-face's own code and parameters (read as files of the
    repository: nothing of the module is imported here)."""
    h = hashlib.sha256()
    for p in sorted((PACKAGE.parent / "dental-face" / "src" / "dentalface").rglob("*")):
        if p.is_file() and p.suffix in (".py", ".yaml", ".json"):
            h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="session")
def heads(scans, tmp_path_factory) -> Path:
    """The heads, made once per session - or, with the cache, kept between runs while the scans, dental-face and
    this file's recipe are the same."""
    out = Path(CACHE) / "faces" if CACHE else tmp_path_factory.mktemp("faces")
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    want = {"version": VERSION, "scans_script_sha256": made["script_sha256"], "dentalface_sha256": _package_sha256()}
    record = out / "made_by.json"
    if not record.is_file() or json.loads(record.read_text(encoding="utf-8")) != want:
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        _make(scans, out)
    return out


def truth(heads: Path, head: str = "right") -> dict:
    return json.loads((heads / head / "made.json").read_text(encoding="utf-8"))


def registration_files(heads: Path, head: str = "right", which=("teeth", "rest", "smile")) -> dict:
    """{name: path} of the head's registration files."""
    d = heads / head
    files = {"teeth": d / "teeth" / "face_registration_teeth.json",
             "rest": d / "to_retractor_rest" / "face_registration_states.json",
             "smile": d / "to_retractor_smile" / "face_registration_states.json",
             "wide": d / "teeth_wide" / "face_registration_teeth.json",
             "other": d / "teeth_other" / "face_registration_teeth.json",
             "unaligned": d / "teeth_unaligned" / "face_registration_teeth.json"}
    return {k: files[k] for k in which}


def add_faces(case_dir: Path, root: Path, heads: Path, head: str = "right", states=STATES,
              registrations=("teeth", "rest", "smile"), scans_from: str | None = None, day: int | None = 0,
              run: bool = True) -> dict:
    """Bring a head's files into a case through the intake (a new batch): each state's result and surface, the
    registrations named; the face studies' days declared; the orchestrator run again (a step whose inputs are
    unchanged is kept, not run). `scans_from`: the head whose imported scans are taken (`declared`: the same
    surfaces, the calibration declared). Returns the stored case."""
    inbox = root / f"inbox-{head}-{len(list(root.glob('inbox-*')))}"
    for state in states:
        src = heads / (scans_from or head) / state
        (inbox / state).mkdir(parents=True)
        for name in ("face_scan.json", "face.ply"):
            shutil.copyfile(src / name, inbox / state / name)
    for name, path in registration_files(heads, {"declared": "right", "cm_declared": "cm"}.get(head, head),
                                         registrations).items():
        (inbox / "registrations").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, inbox / "registrations" / f"{name}.json")
    rep = manifest.report(case_dir)
    intake.intake(inbox, case_dir, {"case_id": rep["case_id"], "synthetic": True, "answers": {}}, CLINICIAN)
    if day is not None:
        keys = [k for k, (m, _) in manifest.study_modalities(case_dir).items() if m == "face_scan"]
        declare.declare(case_dir, CLINICIAN, days_from_anchor={k: day for k in keys})
    return orchestrate.run(case_dir, CLINICIAN) if run else manifest.refresh(case_dir)


def add_wide_scan(case_dir: Path, root: Path, scans: Path) -> None:
    """The scan visit of the wider arch (its mesh and its dental-seg document), answered into its own study and
    declared as the other visits are."""
    made = json.loads((scans / "made.json").read_text(encoding="utf-8"))
    sid = made["variants"]["wide"]["scan_ids"]["upper"]
    inbox = root / "inbox-wide"
    inbox.mkdir()
    answers = {}
    for ext, role in (("ply", "intraoral_scan_upper"), ("json", None)):
        raw = (scans / "scans" / "wide" / f"{sid}.{ext}").read_bytes()
        (inbox / f"demo_upper_20900101.{ext}").write_bytes(raw)
        answers[hashlib.sha256(raw).hexdigest()] = {k: v for k, v in (("role", role), ("study", WIDE)) if v}
    rep = manifest.report(case_dir)
    intake.intake(inbox, case_dir, {"case_id": rep["case_id"], "synthetic": True, "answers": answers}, CLINICIAN)
    declare.declare(case_dir, CLINICIAN, dentition_stage={WIDE: "permanent"}, age_at_study={WIDE: (29, "years")},
                    days_from_anchor={WIDE: 0})


@pytest.fixture(scope="session")
def face_case(fused, heads, tmp_path_factory):
    """The fused case with the right head: its three scans and their three registrations, by the intake."""
    root = tmp_path_factory.mktemp("face_case")
    case_dir = copy_of(fused, root)
    doc = add_faces(case_dir, root, heads)
    return case_dir, doc


def face_studies(doc: dict) -> dict:
    """{state: study key} of the case's face studies."""
    return {s["face_scan_state"]: s["study_key"] for s in doc["studies"] if s["modality"] == "face_scan"}


def face_reg(doc: dict, face_study: str, with_study: str | None = None) -> dict:
    return next(g for g in doc["face_registrations"] if g["face_study"] == face_study
                and (with_study is None or g["with_study"] == with_study))


def checks(reg: dict) -> dict:
    return {c["check"]: c["state"] for c in reg["checks"]}


def codes(reg: dict, check: str) -> list:
    return next(c for c in reg["checks"] if c["check"] == check)["codes"]


__all__ = ["CLINICIAN", "FACE", "FACE_SLIDING", "FACE_TEST", "STATES", "STUDY", "WIDE", "add_faces",
           "add_wide_scan", "checks", "codes", "face_case", "face_reg", "face_studies", "heads",
           "registration_files", "sha", "truth"]
