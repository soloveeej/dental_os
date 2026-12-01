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
  module's own (another than the case's: the platform shows what it finds).

The clinician's declarations: every study of an adult in permanent dentition, 29 years, female, day 0, the scans in
habitual occlusion. The case id is the platform's synthetic one; the inbox names carry synthetic years only.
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
    clinician = roles.Actor("clinician", "dr-demo")
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": answers}, clinician)
    studies = {k: m for k, (m, _) in manifest.study_modalities(case_dir).items() if m != "attachment"}
    declare.declare(case_dir, clinician, dentition_stage={k: "permanent" for k in studies}, sex="female",
                    age_at_study={k: (29, "years") for k in studies}, days_from_anchor={k: 0 for k in studies},
                    mandible_state={k: "habitual_occlusion" for k, m in studies.items() if m in ("intraoral_scan", "cbct")})
    doc = orchestrate.run(case_dir, clinician)
    print(f"demo case: {case_dir} (version {doc['case_version']}, {len(doc['module_results'])} module results, "
          f"{len(doc['views'])} files for display)")
    print(f"uv run dentalcase serve {case_dir} --viewer apps/patient-viewer/web --actor clinician:dr-demo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
