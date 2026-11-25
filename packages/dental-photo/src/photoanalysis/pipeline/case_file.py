"""Case folder for the CLI and the evaluation runs: `case.yaml` + photos + annotations.

case_id: K4Q7M2PA
timepoint: {kind: initial, index: 0, scan_visit: 1, days_from_first_scan: 0}
patient: {age_years: 29, sex: female}            # optional; complaints never go here
first_scan_date: 2026-09-01                       # optional: turns EXIF dates into days_from_first_scan
images:
  - {file: smile.jpg, view: eo_frontal_smile, parity: direct, capture_day: 0}
  - {file: buccal_r.jpg, view: io_buccal, side: right}
annotations: annotations.json                     # optional; JSON or CVAT for images 1.1 XML
head_poses: {smile.jpg: {yaw_deg: 1.0, pitch_deg: -2.0, roll_deg: 0.0, sigma_deg: 2.0}}   # optional
scan:                                             # optional; same visit as the photos
  id: K4Q7M2PA_upper
  # either the segmented meshes of block 2 (mesh + teeth3ds_v1 labels JSON) - measured by photoanalysis.stl:
  upper_mesh: K4Q7M2PA_upper.stl
  upper_labels: K4Q7M2PA_upper.json
  lower_mesh: K4Q7M2PA_lower.stl
  lower_labels: K4Q7M2PA_lower.json
  # or the measurements themselves (they override the meshes when both are given):
  widths_mm: {11: 8.6, 21: 8.5, sigma: 0.05}      # projected on the frontal plane of the arch
  crowns_mm: {11: [10.2, 0.1], 21: [10.1, 0.1]}   # clinical crown height, 1 sigma
  occlusion_verified: true
  lower_to_upper_midline_mm: -1.2
treatment_events: [{kind: ipr, fdi: [11, 21], day: 14}]
doctor_same_timepoint: false
language: uk
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml

from ..analyzers.crosscheck.checks import ScanFacts
from ..analyzers.view.models import DoctorView
from ..calibration.l1 import StlIncisorWidths
from ..core.types import PatientContext, TreatmentEvent
from ..ingest.annotations import load_annotations
from .run import CaseInput, ImageInput, ScanInput


def load_case(folder: str | Path) -> CaseInput:
    root = Path(folder)
    spec: dict[str, Any] = yaml.safe_load((root / "case.yaml").read_text(encoding="utf-8"))
    images = []
    for item in spec["images"]:
        view = None
        if item.get("view"):
            view = DoctorView(item["view"], item.get("side", "none"), item.get("arch", "none"), int(item.get("rotation_deg", 0)))
        images.append(ImageInput((root / item["file"]).read_bytes(), item["file"], image_id=item.get("image_id"),
                                 view_hint=view, parity_hint=item.get("parity"), capture_day=item.get("capture_day"),
                                 excluded=bool(item.get("excluded", False))))
    annotations = load_annotations(root / spec["annotations"]) if spec.get("annotations") else {}
    p = spec.get("patient") or {}
    patient = PatientContext(age_years=p.get("age_years"), sex=p.get("sex", "unspecified"),
                             norm_profile_id=p.get("norm_profile_id"), dentition=p.get("dentition", "unknown"),
                             aesthetic_priorities=list(p.get("aesthetic_priorities", [])))
    scan = None
    if spec.get("scan"):
        s = spec["scan"]
        scan_day = int(s.get("scan_day", spec.get("timepoint", {}).get("days_from_first_scan", 0) or 0))
        first = spec.get("first_scan_date")
        first_date = date.fromisoformat(str(first)) if first else None
        measured = None
        if s.get("upper_mesh") and s.get("upper_labels"):
            from .scan_facts import scan_input_from_files

            measured, _ = scan_input_from_files(
                root / s["upper_mesh"], root / s["upper_labels"],
                root / s["lower_mesh"] if s.get("lower_mesh") else None,
                root / s["lower_labels"] if s.get("lower_labels") else None,
                scan_id=s.get("id"), scan_day=scan_day, first_scan_date=first_date)
        widths = measured.widths if measured else None
        # a scan whose labels contradict its geometry, or one dental-seg withheld, is not measured at all - neither
        # from the meshes nor from numbers written for the same scan (audit P1-12, decision 10 a; audit P2-02)
        usable = not (measured and not measured.facts.usable)
        if s.get("widths_mm") and usable:
            w = s["widths_mm"]
            widths = StlIncisorWidths(float(w[11]), float(w[21]), float(w.get("sigma", 0.05)), scan_day, s.get("id"))
        crowns = dict(measured.crowns) if measured else {}
        if usable:
            crowns.update({int(k): (float(v[0]), float(v[1])) for k, v in (s.get("crowns_mm") or {}).items()})
        facts = measured.facts if measured else ScanFacts(scan_id=s.get("id"), scan_day=scan_day)
        for key in ("occlusion_verified", "occlusion_reason", "lower_to_upper_midline_mm"):
            if key in s and usable:
                setattr(facts, key, s[key])
        facts.width_11_mm = widths.width_11_mm if widths else None
        patient.has_stl = True
        if s.get("refs"):
            patient.scan_refs = {"upper": s["refs"].get("upper"), "lower": s["refs"].get("lower")}
        scan = ScanInput(widths, crowns, facts, first_date)
    events = [TreatmentEvent(e["kind"], tuple(int(f) for f in e["fdi"]), int(e["day"]), e.get("source", "doctor"))
              for e in spec.get("treatment_events", [])]
    return CaseInput(
        case_id=spec["case_id"], images=images,
        timepoint=spec.get("timepoint", {"kind": "initial", "index": 0, "scan_visit": 1, "days_from_first_scan": 0}),
        patient=patient, annotations=annotations, head_poses=spec.get("head_poses") or {}, scan=scan,
        treatment_events=events, doctor_same_timepoint=bool(spec.get("doctor_same_timepoint", False)),
        protocol_id=spec.get("protocol_id", "aao_abo_standard_v1"), language=spec.get("language", "uk"))
