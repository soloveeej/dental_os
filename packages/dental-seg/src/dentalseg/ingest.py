"""Ingest checks that run before segmentation: STL weld ambiguity (IN-01, K-12) and scene v0 (IN-10).

Weld: dental-seg welds STL by exact position (6 decimals, first-occurrence order); labeler 1.1 welds the
same file with three.js ``mergeVertices(1e-6)``. Both give the same vertex array for exactly repeated
corners, which is how scanners write STL (tests/dentalseg/test_ds_weld.py). Distinct corners closer
than about 2e-6 mm can be bucketed differently by the two rules, so such pairs are counted and flagged
``weld_ambiguous`` instead of being trusted.

Scene v0: only what Phase 1 can tell from geometry, the canonical frame and the anonymiser's scan
statistics - a closed model with a base (the frame's occlusal cue came from the base: the same cue
ModelChooser uses, so the scene and the model choice cannot disagree), a partial scan (no U shape) and
several separate pieces (both arches or a bite in one file?). Impressions, edentulism and software
processing are not detected yet (null with a reason).
"""

from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

WELD_AMBIGUITY_MM = 2e-6


def near_duplicate_pairs(V, tol: float = WELD_AMBIGUITY_MM) -> int:
    """Number of pairs of distinct vertices closer than ``tol`` (0 for an exact weld of a scanner STL)."""
    V = np.asarray(V, dtype=np.float64)
    if len(V) < 2:
        return 0
    return len(cKDTree(V).query_pairs(r=tol))


def classify_scene(full_arch_like: bool, orientation_quality: dict, stats: dict | None = None,
                   cues: dict | None = None, thresholds: dict | None = None) -> dict:
    """scene_type, partial and the flags that go with them (v0). ``stats``: anonymize.scan_stats. ``cues``: the
    partial-scan cues of the mesh (``partial.partial_cues``, D-69); they mark a scan partial only with calibrated
    thresholds (none until the calibration), so until then partial means "not U-shaped"."""
    from .partial import cue_partial

    stats = stats or {}
    closed = orientation_quality.get("occlusal_method") == "base"
    partial = not full_arch_like
    why = "the scan is not U-shaped (partial arch?)"
    if not partial:
        partial, why = cue_partial(cues, thresholds)
    flags = []
    if partial:
        flags.append({"code": "partial_scan", "target": "scan", "severity": "review",
                      "reason": f"{why}; partial-scan numbering comes in Phase 2, so check the numbers"})
    frac = float(stats.get("second_piece_frac") or 0.0)
    if frac > 0.05:
        flags.append({"code": "both_arches_in_file", "target": "scan", "severity": "review",
                      "reason": f"{stats.get('pieces')} separate pieces, the second is {100 * frac:.0f}% of the "
                                "faces: both arches or a bite in one file?"})
    scene_type = "closed_model" if closed else ("partial" if partial else "open_scan")
    return {"scene_type": scene_type, "partial": partial, "flags": flags}
