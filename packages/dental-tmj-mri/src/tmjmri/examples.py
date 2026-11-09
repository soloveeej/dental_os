"""SYNTHETIC example documents (no patient data). Used by tests and by `tmjmri examples`.

The measurements below are invented to exercise the rules; they describe no real person.
"""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

from .assemble import (ClinicalContext, ClosedSlice, JointInput, JointSpace, OpenSlice, SeriesLandmarks,
                       SeriesPairCheck, assemble_joint, build_findings, flags_from_findings)
from .ingest.orientation import FALSE_VARIANTS
from .rules import RuleSet, load_rules
from .schemas import validate

FIXED_NOW = _dt.datetime(2026, 10, 30, 12, 0, tzinfo=_dt.timezone.utc)
SYNTHETIC_ID = "SYNTH0001"


def _angles(v: float, e: float | None = None) -> dict[str, float | None]:
    """Primary (condyle_centre_vertical) and secondary (eminence_slope_perpendicular) angles."""
    return {"condyle_centre_vertical": v, "eminence_slope_perpendicular": e if e is not None else v - 10.0,
            "frankfort_perpendicular": None}


def _landmarks(x: float, *refs: str, open_ref: str | None = None) -> list[SeriesLandmarks]:
    """Invented landmarks in LPS mm (+x left, -y anterior, +z superior) that agree with anatomy:
    the fossa roof 6 mm above the condylar centre, the eminence apex 10 mm anterior to the roof;
    at opening the condyle has moved 12 mm forward and 4 mm down."""
    centre, roof, apex = [x, 0.0, 0.0], [x, 0.0, 6.0], [x, -10.0, 0.0]
    out = [SeriesLandmarks(r, roof, centre, apex) for r in refs]
    if open_ref:
        out.append(SeriesLandmarks(open_ref, roof, [x, -12.0, -4.0], apex))
    return out


def _pairs(closed: str, opened: str, coronal: str) -> list[SeriesPairCheck]:
    """Invented results of the cross-series check of the joint's three series (one frame of
    reference): every ordered pair matched, the own transform well ahead of every false variant."""
    series = {closed: ("closed", True), opened: ("open", True), coronal: ("closed", False)}
    return [SeriesPairCheck(a, b, True, series[a][0], series[b][0], series[b][1], 12000, True, 1.40,
                            {name: 1.20 for name in FALSE_VARIANTS})
            for a in series for b in series if a != b]


def synthetic_ddwr_right() -> JointInput:
    """Anterior displacement on all thirds, reduces at opening (DDwR)."""
    return JointInput(
        side="R", laterality_method="geometry_relative",
        closed_slices=[ClosedSlice(r, "visible", _angles(48.0), "anterior", "se_0123456789ab", i,
                                   pb_tangent_offset_deg=2.0)
                       for i, r in ((3, "lateral"), (5, "central"), (7, "medial"))],
        open_slices=[OpenSlice(r, "between", "se_ba9876543210", i) for i, r in ((3, "lateral"), (5, "central"), (7, "medial"))],
        mouth_state_source="description_tokens", translation_mm=14.2, apex_offset_mm=0.4,
        open_pixel_spacing_mm=0.5, closed_pixel_spacing_mm=0.5, disc_shift_mm=6.5, coronal_available=True, ml_component="none",
        ml_series_ref="se_c0c0c0c0c0c1",
        effusion_assessed=True, effusion_sequence="reference", larheim_grade="moderate", fluid_beyond_contours="no",
        joint_spaces=[JointSpace("central", anterior_mm=2.1, posterior_mm=3.4)],
        series_landmarks=_landmarks(-50.0, "se_0123456789ab", "se_c0c0c0c0c0c1", open_ref="se_ba9876543210"),
        series_pair_checks=_pairs("se_0123456789ab", "se_ba9876543210", "se_c0c0c0c0c0c1"),
    )


def synthetic_ddwor_left() -> JointInput:
    """Anterior displacement that does not reduce (DDwoR) at submaximal opening; the disc barely
    moves but stays anterior, so it is DDwoR and not a stuck disc (decision 2026-10-31, item 6);
    marked effusion with marrow edema -> radiologist reading recommended (item 7); clinical
    opening 33 mm incl. overlap."""
    return JointInput(
        side="L", laterality_method="geometry_relative",
        closed_slices=[ClosedSlice(r, "visible", _angles(70.0), "anterior", "se_00aa11bb22cc", i)
                       for i, r in ((3, "lateral"), (5, "central"), (7, "medial"))],
        open_slices=[OpenSlice(r, "anterior", "se_33dd44ee55ff", i) for i, r in ((3, "lateral"), (5, "central"), (7, "medial"))],
        mouth_state_source="description_tokens", translation_mm=9.0, apex_offset_mm=-4.0,
        open_pixel_spacing_mm=0.5, closed_pixel_spacing_mm=0.5, disc_shift_mm=1.0, coronal_available=True, ml_component="medial",
        ml_series_ref="se_c0c0c0c0c0c2",
        series_landmarks=_landmarks(50.0, "se_00aa11bb22cc", "se_c0c0c0c0c0c2", open_ref="se_33dd44ee55ff"),
        series_pair_checks=_pairs("se_00aa11bb22cc", "se_33dd44ee55ff", "se_c0c0c0c0c0c2"),
        effusion_assessed=True, effusion_sequence="reference", larheim_grade="marked", fluid_beyond_contours="yes",
        marrow_assessed=True, marrow_edema_sequence="fs_fluid", marrow_sclerosis_sequences_ok=True,
        edema="yes", sclerosis="no",
        osseous_assessed=True,
        osseous_findings=[{"type": "flattening", "location": "condyle", "size_mm": None,
                           "visible_in_two_orientations": True, "merged_with_erosion": False, "evidence_ref": None}],
        clinical=ClinicalContext(interval_days=12, max_assisted_opening_mm=33.0, includes_vertical_overlap=True),
    )


def synthetic_study() -> dict:
    return {
        "pseudo_id": SYNTHETIC_ID,
        "acquired_at": None,
        "patient_age_years": None,
        "pediatric_mode": "unknown",
        "scanner": {"vendor": "siemens", "model": "SYNTHETIC", "field_T": 3.0, "field_validated": True},
        "series_found": [
            {"series_ref": "se_0123456789ab", "sequence_class": "PD", "fat_suppressed": False,
             "plane": "oblique_sagittal", "side": "R", "mouth_state": "closed", "used_for": ["disc_closed"]},
        ],
        "quality": {"status": "diagnostic", "reasons": []},
        "ood_flags": [],
    }


def synthetic_clinical_input() -> dict:
    return {
        "schema_version": "0.2.0",               # clinical_input schema (unchanged)
        "pseudo_id": SYNTHETIC_ID,
        "interval_days_exam_to_mri": 12,
        "dc_tmd_axis1": {"max_unassisted_opening_mm": 30.0, "max_assisted_opening_mm": 33.0,
                         "openings_include_vertical_incisal_overlap": True, "vertical_incisal_overlap_mm": 3.0,
                         "locking_history": {"L": {"closed_lock": True}}},
        "history": {"age_years": None, "sex": None, "orthodontic_appliances_present": False},
    }


def build_examples(rules: RuleSet | None = None) -> dict[str, dict]:
    rules = rules or load_rules()
    joints = [assemble_joint(synthetic_ddwr_right(), rules), assemble_joint(synthetic_ddwor_left(), rules)]
    findings = build_findings(synthetic_study(), joints, rules, models={}, now=FIXED_NOW, record_git_sha=False)
    flags = flags_from_findings(findings, now=FIXED_NOW)
    docs = {"tmj_findings": findings, "tmj_flags": flags, "clinical_input": synthetic_clinical_input()}
    validate("findings", findings)
    validate("flags", flags)
    validate("clinical_input", docs["clinical_input"])
    return docs


def write_examples(out_dir: str | Path) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, doc in build_examples().items():
        p = out / f"{name}.synthetic.json"
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        paths.append(p)
    return paths
