import numpy as np
import pytest

from photoanalysis.analyzers.parity.fusion import ParityEvidence, decide_parity, resolve_side
from photoanalysis.analyzers.protocol.completeness import assess_protocol
from photoanalysis.analyzers.qc.rules import assess_quality
from photoanalysis.core.types import ImageState, NormalizedImage, ParityDecision, QCResult, ViewPrediction

SIDE_DEP = {"eo_frontal_smile", "io_buccal", "io_occlusal", "io_frontal_occlusion"}


def _state(image_id, view, side="none", arch="none", pixels=None, score=0.9):
    px = pixels if pixels is not None else np.full((400, 600, 3), 128, np.uint8)
    s = ImageState(NormalizedImage(image_id, px, "0" * 64), ViewPrediction(view, 1.0, "doctor", visible_side=side, arch=arch),
                   side=side, arch=arch)
    s.qc = QCResult(score, "good", [], ["occlusion_right", "occlusion_left", "smile"], [])
    return s


def test_blur_and_exposure_are_detected(cfg):
    rng = np.random.default_rng(0)
    sharp = np.clip(128 + rng.normal(0, 30, (512, 768, 1)), 0, 255).astype(np.uint8).repeat(3, axis=2)
    import cv2
    blurred = cv2.GaussianBlur(sharp, (0, 0), 6)
    dark = (sharp * 0.15).astype(np.uint8)
    codes = lambda px: {i.code for i in assess_quality(_state("x", "io_frontal_occlusion", pixels=px), cfg).issues}
    assert "BLUR" not in codes(sharp)
    assert "BLUR" in codes(blurred)
    assert "EXPOSURE_LOW" in codes(dark)


def test_parity_doctor_wins_and_prior_alone_never_decides():
    s1, s2 = _state("a", "eo_frontal_smile"), _state("b", "eo_frontal_smile")
    ev = ParityEvidence()
    ev.doctor["a"] = "mirrored"
    ev.add("b", "uploader_prior", 9.0)  # very strong prior, but alone
    d = decide_parity([s1, s2], ev, SIDE_DEP)
    assert d["a"].value == "mirrored" and d["a"].evidence == ["doctor"]
    assert d["b"].value == "undetermined"


def test_parity_strong_evidence_and_symmetric_threshold():
    s = _state("a", "io_occlusal", arch="upper")
    for llr, expected in ((6.0, "mirrored"), (-6.0, "direct"), (2.0, "undetermined"), (-2.0, "undetermined")):
        ev = ParityEvidence()
        ev.add("a", "mirror_artifacts", llr)
        assert decide_parity([s], ev, SIDE_DEP)["a"].value == expected


@pytest.mark.parametrize("kind", ["stl_match", "stl_incisal_pattern"])
def test_scan_evidence_counts_only_with_a_scan_side_known_from_elsewhere(kind):
    """Audit P2-03 (ЗК-12): the scan's side comes from its labels, so its evidence on a photo's parity counts only
    when that side is verified by something else - photo and scan never vouch for each other."""
    s = _state("a", "io_occlusal", arch="upper")
    for verified, expected in ((False, "undetermined"), (True, "mirrored")):
        ev = ParityEvidence(scan_side_verified=verified)
        ev.add("a", kind, 6.0)
        d = decide_parity([s], ev, SIDE_DEP)["a"]
        assert d.value == expected and (kind in d.evidence) is verified


def test_buccal_pair_set_prior_decides_jointly():
    # two buccals both seen as "left": one of them is mirrored; mirror artifacts on b point at b
    a, b = _state("a", "io_buccal", side="left"), _state("b", "io_buccal", side="left")
    ev = ParityEvidence()
    ev.add("b", "mirror_artifacts", 4.0)
    ev.add("a", "mirror_artifacts", -1.0)
    d = decide_parity([a, b], ev, SIDE_DEP)
    assert d["b"].value == "mirrored" and d["a"].value == "direct"
    b.parity, a.parity = d["b"], d["a"]
    assert resolve_side(b) == "right" and resolve_side(a) == "left"


def test_protocol_missing_and_ambiguous(cfg):
    s = _state("a", "io_buccal", side="right")
    s.parity = ParityDecision("undetermined", 0.5, [])
    p = assess_protocol([s, _state("b", "eo_frontal_smile")], cfg)
    rows = {r["slot"]: r for r in p["slots"]}
    assert rows["io_buccal:right"]["status"] == "ambiguous" and rows["io_buccal:left"]["status"] == "ambiguous"
    assert rows["eo_frontal_smile"]["status"] == "present"
    assert "eo_frontal_rest" in p["missing"] and p["complete"] is False
