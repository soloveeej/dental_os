"""Synthetic patient generator (requirement PLT-SYN-01; brief, section 11).

`make_case(out_dir, modalities, ...)` lays out a case folder with the modules' own outputs (the fixtures that
`scripts/make_module_fixtures.py` makes with each module's command, pipeline or example), names them as the
intake does, writes the intake manifest and builds the case document. Nothing in a module output is edited.

Phase 1a covers every combination of modalities with the sub-variant rows of the approved matrix (step 0b,
section 6): one jaw or both; with or without a bite registration (read here as the mandible state of the scans,
declared by the clinician as habitual occlusion, or not declared: unknown); the clinician's declarations (none; an
adult or a child, with every study's day from the anchor at day 0; the dentition stage without an age or a day);
the dental-ct run (research mode, the module's default clinical mode, blocked by an
unconfirmed orientation, a small field of view of one jaw); the cephalogram with or without an age; all photos,
only intraoral or only extraoral ones, or none (the photo module's failed result); the face-scan states; and a
damaged file at intake.

The face scan (phase 4) is dental-face's own synthetic head - a parametric surface, not a person's face - as its
import wrote it: the result (`face_scan.v1`) and the surface it names, in the state asked for; `unknown` is the
surface without its result (the study's state is its result's own, so there is none). The head's teeth are the
package's own arch: no scan of the phase 1a fixtures holds them, and a registration with the teeth comes with the
phantom cases of the tests (tests/phantom_faces.py), made by the modules on dental-ct's phantom.

The synthetic adult is one person where the modules state it: 29 years and female, as the photo module's own
example patient, with the cephalogram measured at 29. Where the modules' own examples come from different
synthetic people, the case says so and phase 1a does not hide it: the module pseudonyms differ (identity
cross-checks come with phase 2, PLT-ID-01), and the scan examples do not hold the teeth of the CBCT phantom
(tooth presence across modalities comes with phase 2). The variants of brief section 11 that need geometry (a
mirrored scan, another patient's CBCT, a moved tooth, an extraction between studies, a stale study) come with
phase 2 as well.
"""
from __future__ import annotations

import json
import shutil
from itertools import combinations
from pathlib import Path

from . import build, vocab

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "data" / "modules"
CASE_ID = "SYNTHPT1"

SCANS = {"upper": ["dental-seg/scan_upper_edentulous.json"], "lower": ["dental-seg/scan_lower_ortho.json"],
         "both": ["dental-seg/scan_upper_edentulous.json", "dental-seg/scan_lower_ortho.json"]}
CHILD_SCANS = {"upper": ["dental-seg/scan_upper_mixed.json"], "lower": ["dental-seg/scan_lower_ortho.json"],
               "both": ["dental-seg/scan_upper_mixed.json", "dental-seg/scan_lower_ortho.json"]}
CT = {"research": ["research/analysis.json", "research/planner.json"],
      "clinical_mode": ["clinical/analysis.json"],
      "blocked": ["blocked/analysis.json", "blocked/planner.json"],
      "small_field": ["small_field/analysis.json"]}
CT_WITH_SCAN = ["research/fusion.json", "research/planner_scan_frame.json"]   # the fusion run of the research phantom
PHOTOS = {"full": "dental-photo/mvp-case-example.json", "intraoral_only": "dental-photo/intraoral_only.json",
          "extraoral_only": "dental-photo/extraoral_only.json", "failed": "dental-photo/failed.json"}
CLINICAL = {
    "none": None,
    # 29, female: the photo module's own example patient; the cephalogram fixture is measured at 29 too
    "adult": {"stage": "permanent", "age_years": 29, "sex": "female", "day": 0},
    "child": {"stage": "mixed", "age_years": 10, "sex": "unspecified", "day": 0},
    # the dentition stage declared, no age and no day: the numbers stay withheld, the studies undated
    "stage_only": {"stage": "permanent", "age_years": None, "sex": "female", "day": None},
}
VARIANTS = {"jaws": ("both", "upper", "lower"), "bite": (True, False), "clinical": tuple(CLINICAL),
            "damaged": (False, True),
            "ct": tuple(CT), "ceph": ("adult", "no_age"), "photo": tuple(PHOTOS),
            "face_state": vocab.FACE_SCAN_STATES}
FACE_STATES = ("rest", "smile", "retractor")        # the states dental-face's fixtures hold
MODULE_FOLDERS = ("dental-seg/", "dental-ct/", "dental-ceph/", "dental-tmj-mri/", "dental-photo/", "dental-face/")


def all_combinations() -> list[tuple[str, ...]]:
    """The 63 non-empty combinations of the six modalities (brief 4.5)."""
    return [c for n in range(1, len(vocab.MODALITIES) + 1) for c in combinations(vocab.MODALITIES, n)]


def manifest(modalities, *, jaws: str = "both", bite: bool = True, clinical: str = "adult", ct: str = "research",
             ceph: str = "adult", photo: str = "full", face_state: str = "smile",
             attachments: tuple[str, ...] = (), damaged: bool = False) -> tuple[dict, list]:
    """The intake manifest and the files it needs: [(fixture path or literal text, case path)]."""
    files: list[tuple[str, str]] = []
    studies = []

    def add(study_key: str, modality: str, module: str, fixtures: list[str], **extra) -> None:
        results = []
        for n, f in enumerate(fixtures, start=1):
            dst = f"modules/{study_key}/{module}-{n}.json"
            files.append((f, dst))
            results.append({"module": module, "path": dst})
        studies.append({"study_key": study_key, "modality": modality, "results": results, **extra})

    child = clinical == "child"
    if "intraoral_scan" in modalities:
        for f in (CHILD_SCANS if child else SCANS)[jaws]:
            jaw = "upper" if "upper" in f else "lower"
            add(f"scan-{jaw}", "intraoral_scan", "dental-seg", [f])
    if "cbct" in modalities:
        names = CT[ct] + (CT_WITH_SCAN if ("intraoral_scan" in modalities and ct == "research") else [])
        add("cbct", "cbct", "dental-ct", [f"dental-ct/{n}" for n in names])
    if "ceph" in modalities:
        add("ceph", "ceph", "dental-ceph", [f"dental-ceph/{ceph}/ceph.json"])
    if "tmj_mri" in modalities:
        add("tmj-mri", "tmj_mri", "dental-tmj-mri",
            ["dental-tmj-mri/tmj_findings.synthetic.json", "dental-tmj-mri/tmj_flags.synthetic.json"])
    if "photo" in modalities:
        add("photo", "photo", "dental-photo", [PHOTOS[photo]])
    if "face_scan" in modalities:
        # dental-face's import of its synthetic head: the result and the surface it names; `unknown`: the surface
        # of the rest scan without its result
        state = face_state if face_state in FACE_STATES else "rest"
        files.append((f"dental-face/{state}/face.ply", "attachments/face-scan-1.ply"))
        add("face-scan", "face_scan", "dental-face", [f"dental-face/{state}/face_scan.json"] if
            face_state in FACE_STATES else [], attachments=["attachments/face-scan-1.ply"])
    for kind in attachments:
        key = f"att-{kind.replace('_', '-')}"
        files.append((f"synthetic attachment {kind}\n", f"attachments/{key}-1.bin"))
        studies.append({"study_key": key, "modality": "attachment", "attachment_kind": kind, "results": [],
                        "attachments": [f"attachments/{key}-1.bin"]})
    spec = CLINICAL[clinical]
    clinical_input = None
    if spec is not None:
        ages = {} if spec["age_years"] is None else {
            s["study_key"]: {"value": spec["age_years"], "unit": "years", "declared_by": "clinician"}
            for s in studies if s["modality"] != "attachment"}
        stages = {s["study_key"]: {"value": spec["stage"], "declared_by": "clinician"}
                  for s in studies if s["modality"] != "attachment"}
        days = {} if spec["day"] is None else {
            s["study_key"]: {"value": spec["day"], "declared_by": "clinician"}
            for s in studies if s["modality"] != "attachment"}
        # the scans of both jaws in the bite: their mandible state is habitual occlusion (brief 5.3, П-18); the
        # cephalogram is taken in it too (its measurements wait for it: Д-174)
        mandible = {s["study_key"]: {"value": "habitual_occlusion", "declared_by": "clinician"}
                    for s in studies if (s["modality"] == "intraoral_scan" and bite and jaws == "both")
                    or s["modality"] == "ceph"}
        clinical_input = {"dentition_stage": stages, "age_at_study": ages, "mandible_state": mandible,
                          "days_from_anchor": days, "sex": spec["sex"]}
    if damaged and any(s["results"] for s in studies):
        # an intake fault, not a module output: the first module file of the case is not readable JSON
        first = next(s["results"][0]["path"] for s in studies if s["results"])
        files = [(f if dst != first else "damaged: not a module output\n", dst) for f, dst in files]
    return {"case_id": CASE_ID, "synthetic": True, "studies": studies, "clinical_input": clinical_input}, files


def lay_out(out_dir, modalities, *, fixtures: Path = FIXTURES, link: bool = False, **variant) -> dict:
    """Write the case folder (module files under the intake's names, attachments, manifest.json); return the
    manifest. With `link`, module files are symbolic links to the fixtures (the combination test)."""
    out_dir = Path(out_dir)
    m, files = manifest(modalities, **variant)
    for src, dst in files:
        target = out_dir / dst
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.startswith(MODULE_FOLDERS):
            if link:
                target.symlink_to((fixtures / src).resolve())
            else:
                shutil.copyfile(fixtures / src, target)
        else:
            target.write_text(src, encoding="utf-8")
    (out_dir / "manifest.json").write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
    return m


def make_case(out_dir, modalities, *, fixtures: Path = FIXTURES, profile: str = "personal_research",
              link: bool = False, write: bool = True, **variant) -> dict:
    """Lay out a synthetic case folder under `out_dir` and return its case document (written unless `write` is
    false)."""
    m = lay_out(out_dir, modalities, fixtures=fixtures, link=link, **variant)
    doc = build.build(m, out_dir, profile=profile)
    return build.write(out_dir, doc) if write else doc
