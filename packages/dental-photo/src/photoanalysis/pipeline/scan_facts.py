"""From the segmented scan of the same visit to what the photo pipeline needs (spec 6.1, 6.5, 5.7).

Inputs are block 2's segmentation (mesh + per-vertex FDI labels, `stl.load_jaw`). Outputs:
- widths of 11 and 21 projected on the frontal plane of the arch (L1),
- clinical crown heights of 13..23 on their labial side (incisor display ratio, gingival display under the lip),
- the occlusion check of the pair (Q1) and, only when it passes, the lower-to-upper midline offset.
The patient frame is built from the segmentation (RAS); the export orientation of the scanner is not trusted.

When the tooth labels contradict the geometry (teeth of quadrants 1/5 not on the patient's right: a mirrored
export or swapped labels), nothing is measured from the scan - no widths for L1, no crown heights, no midline -
and the failed check travels in `ScanFacts.side_check` to the result (audit P1-12, decision 10 a).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np

from ..analyzers.crosscheck.checks import ScanFacts
from ..calibration.l1 import StlIncisorWidths
from .run import ScanInput

WIDTH_SIGMA_MM = 0.05            # STL measurement of a contact-to-contact width [verify on the clinic's scans]
WIDTH_SIGMA_EXTREME_MM = 0.20    # a contact replaced by the tooth's extreme point (open contact, missing 12/22)
CROWN_SIGMA_MM = 0.15            # zenith on the mesh margin vs the visible zenith [verify]
CROWN_TEETH = (13, 12, 11, 21, 22, 23)
# a crown height with one of these is not used: the zenith is not apical to the incisal edge, or an object (bracket,
# attachment ...) covers part of the labial margin, so the scan does not show where the gingiva meets the tooth
CROWN_NOT_USED = {"ZENITH_NOT_APICAL_TO_INCISAL", "MARGIN_COVERED_BY_OBJECT"}


def scan_input_from_jaws(upper, lower=None, *, scan_id: str | None = None, scan_day: int = 0,
                         first_scan_date: date | None = None) -> tuple[ScanInput, dict]:
    """`upper` / `lower` are `stl.JawMesh`. Returns the ScanInput and an audit dict (flags, frame quality)."""
    from ..stl import anatomical_frame, clinical_crown, contact_point, incisor_widths, occlusion_check

    frame = anatomical_frame(upper, lower)
    audit: dict = {"frame_side_check": frame.side_check, "flags": {},
                   "label_source": {j.jaw: {k: j.source.get(k) for k in ("format", "label_status", "mesh_mode")}
                                    for j in (upper, lower) if j is not None}}
    facts = ScanFacts(scan_id=scan_id, scan_day=scan_day, side_check=bool(frame.side_check),
                      side_violations=sorted(int(f) for f in frame.quality.get("side_violations", [])),
                      supernumerary_near=sorted(set(upper.source.get("supernumerary_near", []))
                                                | set((lower.source if lower is not None else {})
                                                      .get("supernumerary_near", []))))
    widths = None
    crowns = {}
    # widths and crowns by FDI number: a label on the wrong side names another tooth (11 <-> 21, 13 <-> 23)
    if frame.side_check:
        w = incisor_widths(upper, frame)
        if 11 in w and 21 in w:
            sig = WIDTH_SIGMA_EXTREME_MM if (w[11].contact_from_extreme or w[21].contact_from_extreme) else WIDTH_SIGMA_MM
            widths = StlIncisorWidths(w[11].projected_width, w[21].projected_width, sig, scan_day, scan_id)
            audit["flags"]["widths"] = sorted(set(w[11].flags) | set(w[21].flags))
        for f in CROWN_TEETH:
            c = clinical_crown(upper, frame, f, labial_only=True)
            if c is not None and not set(c.flags) & CROWN_NOT_USED:
                crowns[f] = (c.crown_height_mm, CROWN_SIGMA_MM)
                if c.flags:
                    audit["flags"][f"crown_{f}"] = list(c.flags)
    facts.width_11_mm = widths.width_11_mm if widths else None
    if lower is not None:
        occ = occlusion_check(upper, lower, frame)
        facts.occlusion_verified, facts.occlusion_reason = occ.ok, occ.reason
        audit["occlusion"] = {"ok": occ.ok, "reason": occ.reason}
        # the direction of the midline offset depends on the patient's side: only with a consistent frame
        if occ.ok and frame.side_check:
            cu, cl = contact_point(upper, 11, 21), contact_point(lower, 41, 31)
            if cu is not None and cl is not None:
                x_up = float(frame.to_ras(np.asarray(cu.point))[0])
                x_lo = float(frame.to_ras(np.asarray(cl.point))[0])
                facts.lower_to_upper_midline_mm = x_lo - x_up   # + lower midline toward the patient's right
    return ScanInput(widths=widths, crowns=crowns, facts=facts, first_scan_date=first_scan_date), audit


def scan_input_from_files(upper_mesh: str | Path, upper_labels: str | Path, lower_mesh: str | Path | None = None,
                          lower_labels: str | Path | None = None, **kw) -> tuple[ScanInput, dict]:
    """The labels files are Teeth3DS-style (``teeth3ds_v1``, dental-seg's v1 export) or dental-seg's 2.0 documents.
    An upper scan dental-seg withheld (``ScanNotUsable``) gives a ScanInput with nothing measured and the reasons in
    ``facts.not_usable``; a withheld lower scan leaves the occlusion unchecked, with the reasons as its reason."""
    from ..stl import load_jaw
    from ..stl.seg2 import ScanNotUsable

    try:
        upper = load_jaw(upper_mesh, upper_labels)
    except ScanNotUsable as exc:
        facts = ScanFacts(scan_id=kw.get("scan_id"), scan_day=kw.get("scan_day", 0),
                          not_usable=[f"upper {r}" for r in exc.reasons])
        return (ScanInput(widths=None, crowns={}, facts=facts, first_scan_date=kw.get("first_scan_date")),
                {"not_usable": facts.not_usable, "flags": {}})
    lower, lower_withheld = None, None
    if lower_mesh and lower_labels:
        try:
            lower = load_jaw(lower_mesh, lower_labels)
        except ScanNotUsable as exc:
            lower_withheld = [f"lower {r}" for r in exc.reasons]
    scan, audit = scan_input_from_jaws(upper, lower, **kw)
    if lower_withheld:
        scan.facts.occlusion_verified, scan.facts.occlusion_reason = None, "; ".join(lower_withheld)
        audit["lower_not_usable"] = lower_withheld
    return scan, audit
