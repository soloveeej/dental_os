"""A synthetic demo case for the viewer (phase 3; the formative check with the user): everything made by the modules
themselves, taken in, declared and run as a clinic would - no patient data (brief, rule 9).

Run from the repository root:

    uv run python packages/dental-case/scripts/make_demo_case.py OUT [--scans MADE]
    uv run dentalcase serve OUT/case --viewer apps/patient-viewer/web --actor clinician:dr-demo

- the CBCT: dental-ct's asymmetric phantom with its label map and its phantom record, as `make_phantom_scans.py` makes
  it (`MADE`, or made here into `OUT/made`);
- three scan visits of it, each with the dental-seg document dental-seg's own `import-v1` wrote: `right` (this
  anatomy), `mirrored` (the same meshes reflected, numbers moved to the other side) and `other` (another anatomy) -
  what the clinician's review layer is for: the platform asks who the visits are and which side they hold;
- the cephalogram: dental-ceph's own phantom tracing (`dentalceph phantom`), measured by the orchestrator;
- the MRI: dental-tmj-mri's own synthetic example findings and flags (its `examples/`), whose pseudonym is the
  module's own (another than the case's: the platform shows what it finds);
- three face scans (phase 4): dental-face's synthetic head - a parametric surface, not a person's face - in its
  three states, showing through the retractor scan's mouth the teeth of the `right` visit's upper jaw; made, imported
  and registered by dental-face's own commands (`dentalface phantom`, `register-teeth`, `register-states`). With the
  shipped parameters nothing of them is verified: each scan can be looked at alone, and is placed in the avatar -
  approximately, on request - only after the clinician's answers about the scan visit and about the face's pairs.

The clinician's declarations: every study of an adult in permanent dentition, 29 years, female, day 0, the scans in
habitual occlusion; a face scan is asked only for its day. The case id is the platform's synthetic one; the inbox
names carry synthetic years only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
VISITS = ("right", "mirrored", "other")
CT = "cbct-a"
FACE_STATES = ("retractor", "rest", "smile")
FACE_NOISE = "0.05"         # the standard deviation of the head's surface points, in millimetres (synthetic data)


def make_faces(made: Path, info: dict, out: Path, bin_dir: Path) -> dict:
    """dental-face's synthetic head with the teeth of the `right` visit's upper scan, in its three states, and its
    registrations - everything by the module's own commands. Returns {inbox name: path}."""
    T = info["variants"]["right"]["true_transform_cbct_to_scan"]
    # the CBCT's frame is LPS: anterior is -y, up is +z; in the scan's frame, the rotation of its transform applied
    anterior, up = [str(-T[i][1]) for i in range(3)], [str(T[i][2]) for i in range(3)]
    mesh = made / "scans" / "right" / f"{info['variants']['right']['scan_ids']['upper']}.ply"

    def run(*args):
        subprocess.run([str(bin_dir / "dentalface"), *map(str, args)], check=True, capture_output=True)

    run("phantom", out, "--teeth", mesh, "--anterior", *anterior, "--up", *up, "--case-id", info["patient"],
        "--noise", FACE_NOISE)
    run("register-teeth", out / "retractor", "--scan", mesh, "--pairs", out / "pairs_teeth.json", "--out",
        out / "teeth")
    files = {"face/registrations/teeth.json": out / "teeth" / "face_registration_teeth.json"}
    for state in ("rest", "smile"):
        run("register-states", out / state, out / "retractor", "--region", out / "region.json", "--pairs",
            out / f"pairs_{state}.json", "--out", out / f"to_retractor_{state}")
        files[f"face/registrations/{state}.json"] = out / f"to_retractor_{state}" / "face_registration_states.json"
    for state in FACE_STATES:
        for name in ("face_scan.json", "face.ply"):
            files[f"face/{state}/{name}"] = out / state / name
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--scans", help="a folder make_phantom_scans.py made (default: made here)")
    a = ap.parse_args(argv)
    from dentalcase import declare, intake, manifest, orchestrate, roles

    out = Path(a.out)
    if (out / "case").exists():
        print(f"{out / 'case'} exists: give an empty folder")
        return 1
    made = Path(a.scans) if a.scans else out / "made"
    if not (made / "made.json").is_file():
        subprocess.run([sys.executable, str(HERE / "make_phantom_scans.py"), str(made)], check=True)
    info = json.loads((made / "made.json").read_text(encoding="utf-8"))
    bin_dir = Path(sys.executable).parent
    gen = out / "gen"
    gen.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(bin_dir / "dentalceph"), "phantom", "--out", str(gen / "ceph_landmarks.json"), "--case-id",
                    "SYNTHPT1", "--pairs", "--age", "29"], check=True, capture_output=True)
    inbox, case_dir = out / "inbox", out / "case"
    answers = {}

    def put(src: Path, name: str, role=None, study=None):
        raw = src.read_bytes()
        (inbox / name).parent.mkdir(parents=True, exist_ok=True)
        (inbox / name).write_bytes(raw)
        if role or study:
            answers[hashlib.sha256(raw).hexdigest()] = {k: v for k, v in (("role", role), ("study", study)) if v}

    for src, name, role in (("phantom-asym_cbct.nii.gz", "ct/demo_20900101.nii.gz", "cbct"),
                            ("phantom-asym_cbct_labels.nii.gz", "ct/demo_labels_20900101.nii.gz", "cbct_labels"),
                            ("phantom-asym_cbct_phantom.json", "ct/demo_record.json", "cbct_record")):
        put(made / "cbct" / src, name, role, CT)
    for v in VISITS:
        study = "scan-" + v
        for jaw, sid in info["variants"][v]["scan_ids"].items():
            put(made / "scans" / v / f"{sid}.ply", f"scans/{v}/demo_{jaw}_20900101.ply", f"intraoral_scan_{jaw}", study)
            put(made / "scans" / v / f"{sid}.json", f"scans/{v}/demo_{jaw}_20900101.json", None, study)
    put(gen / "ceph_landmarks.json", "ceph/demo_ceph_20900101.json")
    examples = REPO / "packages" / "dental-tmj-mri" / "examples"
    put(examples / "tmj_findings.synthetic.json", "mri/tmj_findings.json")
    put(examples / "tmj_flags.synthetic.json", "mri/tmj_flags.json")
    for name, src in make_faces(made, info, gen / "faces", bin_dir).items():
        put(src, name)
    clinician = roles.Actor("clinician", "dr-demo")
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": answers}, clinician)
    studies = {k: m for k, (m, _) in manifest.study_modalities(case_dir).items() if m != "attachment"}
    asked = {k: m for k, m in studies.items() if m != "face_scan"}        # a face scan is asked only for its day
    declare.declare(case_dir, clinician, dentition_stage={k: "permanent" for k in asked}, sex="female",
                    age_at_study={k: (29, "years") for k in asked}, days_from_anchor={k: 0 for k in studies},
                    mandible_state={k: "habitual_occlusion" for k, m in studies.items() if m in ("intraoral_scan", "cbct", "ceph")})
    doc = orchestrate.run(case_dir, clinician)
    print(f"demo case: {case_dir} (version {doc['case_version']}, {len(doc['module_results'])} module results, "
          f"{len(doc['views'])} files for display)")
    print(f"uv run dentalcase serve {case_dir} --viewer apps/patient-viewer/web --actor clinician:dr-demo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
