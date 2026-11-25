"""Case folder for the CLI and the evaluation runs: `case.yaml` + photos + annotations.

Days count from the patient's anchor date in the clinic's ID table (`days_from_anchor`, R-ANON-07; photo audit
P2-01): `photoanalysis import` writes them for the photos in `manifest_photo.csv`, the scan's import in its
`manifest.csv`. The earlier fields that counted from the first scan (`first_scan_date`, `days_from_first_scan`,
`capture_day`, `scan_day`) are refused, never read with another meaning; a photo's own (EXIF) date is never used.

case_id: K4Q7M2PA
timepoint: {kind: initial, index: 0, scan_visit: 1, days_from_anchor: 0}   # the visit's day; optional
patient: {age_years: 29, sex: female}            # optional; complaints never go here
photos_manifest: manifest_photo.csv               # optional: the photos' days by file name (photoanalysis import)
images:
  - {file: K4Q7M2PA_photo.jpg, view: eo_frontal_smile, parity: direct}      # day from the manifest
  - {file: K4Q7M2PA_photo2.jpg, view: io_buccal, side: right, day: 2}       # or given here
annotations: annotations.json                     # optional; JSON or CVAT for images 1.1 XML
head_poses: {K4Q7M2PA_photo.jpg: {yaw_deg: 1.0, pitch_deg: -2.0, roll_deg: 0.0, sigma_deg: 2.0}}   # optional
scan:                                             # optional; same visit as the photos
  id: K4Q7M2PA_upper
  day: 0                                          # the scan's days_from_anchor; default: the timepoint's
  # either the segmented meshes of block 2 - dental-seg's 2.0 document (or its v1 export, or a teeth3ds_v1 labels
  # file) with the mesh it labels - measured by photoanalysis.stl:
  upper_mesh: K4Q7M2PA_upper.ply
  upper_labels: K4Q7M2PA_upper.json
  lower_mesh: K4Q7M2PA_lower.ply
  lower_labels: K4Q7M2PA_lower.json
  # or the measurements themselves (they override the meshes when both are given):
  widths_mm: {11: 8.6, 21: 8.5, sigma: 0.05}      # projected on the frontal plane of the arch
  crowns_mm: {11: [10.2, 0.1], 21: [10.1, 0.1]}   # clinical crown height, 1 sigma
  occlusion_verified: true
  lower_to_upper_midline_mm: -1.2
treatment_events: [{kind: ipr, fdi: [11, 21], day: 14}]   # days from the anchor
doctor_same_timepoint: false
language: uk
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import yaml

from ..analyzers.crosscheck.checks import ScanFacts
from ..analyzers.view.models import DoctorView
from ..calibration.l1 import StlIncisorWidths
from ..core.types import PatientContext, TreatmentEvent
from ..ingest.annotations import load_annotations
from .run import CaseInput, ImageInput, ScanInput


OLD_DAY_FIELDS = ("first_scan_date", "days_from_first_scan", "capture_day", "scan_day")


def _old_day_fields(spec: dict[str, Any]) -> list[str]:
    found = [k for k in ("first_scan_date",) if k in spec]
    found += [f"timepoint.{k}" for k in OLD_DAY_FIELDS if k in (spec.get("timepoint") or {})]
    found += sorted({f"images[].{k}" for item in spec.get("images", []) for k in OLD_DAY_FIELDS if k in item})
    found += [f"scan.{k}" for k in OLD_DAY_FIELDS if k in (spec.get("scan") or {})]
    return found


def _manifest_days(path: Path) -> dict[str, int | None]:
    """``{file: days_from_anchor}`` of photoanalysis import's manifest (an empty cell: the photo is undated)."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return {r["file"]: (int(r["days_from_anchor"]) if str(r.get("days_from_anchor") or "").strip() else None)
                for r in csv.DictReader(fh) if r.get("file")}


def _day(value: Any, what: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"case.yaml: {what} must be a whole number of days from the patient's anchor")
    return value


def load_case(folder: str | Path) -> CaseInput:
    root = Path(folder)
    spec: dict[str, Any] = yaml.safe_load((root / "case.yaml").read_text(encoding="utf-8"))
    old = _old_day_fields(spec)
    if old:
        raise ValueError(f"case.yaml: {', '.join(old)} counted days from the first scan and are no longer read: days "
                         "count from the patient's anchor (timepoint.days_from_anchor, images[].day, scan.day; "
                         "photoanalysis import writes the photos' days) - photo audit P2-01")
    manifest = _manifest_days(root / spec["photos_manifest"]) if spec.get("photos_manifest") else {}
    timepoint = spec.get("timepoint", {"kind": "initial", "index": 0, "scan_visit": 1, "days_from_anchor": None})
    _day(timepoint.get("days_from_anchor"), "timepoint.days_from_anchor")
    images = []
    for item in spec["images"]:
        view = None
        if item.get("view"):
            view = DoctorView(item["view"], item.get("side", "none"), item.get("arch", "none"), int(item.get("rotation_deg", 0)))
        day = _day(item["day"], "images[].day") if "day" in item else manifest.get(item["file"])
        images.append(ImageInput((root / item["file"]).read_bytes(), item["file"], image_id=item.get("image_id"),
                                 view_hint=view, parity_hint=item.get("parity"), capture_day=day,
                                 excluded=bool(item.get("excluded", False))))
    annotations = load_annotations(root / spec["annotations"]) if spec.get("annotations") else {}
    p = spec.get("patient") or {}
    patient = PatientContext(age_years=p.get("age_years"), sex=p.get("sex", "unspecified"),
                             norm_profile_id=p.get("norm_profile_id"), dentition=p.get("dentition", "unknown"),
                             aesthetic_priorities=list(p.get("aesthetic_priorities", [])))
    scan = None
    if spec.get("scan"):
        s = spec["scan"]
        scan_day = _day(s["day"], "scan.day") if "day" in s else timepoint.get("days_from_anchor")
        measured = None
        if s.get("upper_mesh") and s.get("upper_labels"):
            from .scan_facts import scan_input_from_files

            measured, _ = scan_input_from_files(
                root / s["upper_mesh"], root / s["upper_labels"],
                root / s["lower_mesh"] if s.get("lower_mesh") else None,
                root / s["lower_labels"] if s.get("lower_labels") else None,
                scan_id=s.get("id"), scan_day=scan_day)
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
        scan = ScanInput(widths, crowns, facts)
    events = [TreatmentEvent(e["kind"], tuple(int(f) for f in e["fdi"]), int(e["day"]), e.get("source", "doctor"))
              for e in spec.get("treatment_events", [])]
    return CaseInput(
        case_id=spec["case_id"], images=images, timepoint=timepoint,
        patient=patient, annotations=annotations, head_poses=spec.get("head_poses") or {}, scan=scan,
        treatment_events=events, doctor_same_timepoint=bool(spec.get("doctor_same_timepoint", False)),
        protocol_id=spec.get("protocol_id", "aao_abo_standard_v1"), language=spec.get("language", "uk"))
