"""Safety rules that no test held (audit 17.11.2026, P1-14): each test here fails when its rule is switched off.

The identifiers (K1, C3, E4 ...) are those of the audit's deliberate breaks; the catalog of breaks and the runner
that switches them off one by one are in `tests/mutations/`.
"""
import copy
from datetime import datetime

import numpy as np
import pytest
import yaml

from photoanalysis.analyzers.crosscheck.checks import ScanFacts, midline_photo_scan
from photoanalysis.analyzers.parity.fusion import ParityEvidence, decide_parity
from photoanalysis.audit.log import AuditLog
from photoanalysis.contracts import check_references
from photoanalysis.core.mirror import mirror_name
from photoanalysis.core.types import (HeadPose, ImageState, NormalizedImage, ParameterResult, ParityDecision,
                                      QCResult, ViewPrediction)
from photoanalysis.ingest.annotations import ImageAnnotation
from photoanalysis.pipeline.run import CaseInput, ImageInput, Providers, run_case
from photoanalysis.planner_bridge.inputs import build_planner_inputs
from photoanalysis.testing import encode_jpeg, synthetic_case, synthetic_image


@pytest.fixture(scope="module")
def doc():
    case, _ = synthetic_case()
    res = run_case(case)
    assert res.problems == []
    return res.result


# --- K1: the pipeline validates the result before it returns it ---------------------------------------------
def test_k1_pipeline_reports_an_invalid_result(monkeypatch):
    import photoanalysis.pipeline.run as run

    real = run.build_summary

    def broken(*a, **kw):
        s = real(*a, **kw)
        s["text"] = s["text"] + " extra"          # the text no longer is its sentences
        return s

    monkeypatch.setattr(run, "build_summary", broken)
    case, _ = synthetic_case()
    assert any("summary text differs" in p for p in run_case(case).problems)


# --- J2-J5: rules of check_references ------------------------------------------------------------------------
def test_j2_parity_on_the_uploader_prior_alone(doc):
    d = copy.deepcopy(doc)
    d["images"][0]["parity"] = {"value": "mirrored", "confidence": 0.99, "threshold": 0.98, "evidence": ["uploader_prior"]}
    assert any("uploader prior alone" in p for p in check_references(d))


def _usable(d, role=None, with_calibration=False):
    for pi in d["planner_inputs"]:
        if pi["usable"] and (role is None or pi["role"] == role) and (pi["calibration_id"] or not with_calibration):
            return pi, next(p for p in d["parameters"] if p["parameter_id"] == pi["parameter_id"])
    raise AssertionError("the synthetic case has no such usable input")


def test_j3_usable_input_with_a_calibration_that_is_not_ok(doc):
    d = copy.deepcopy(doc)
    pi, _ = _usable(d, with_calibration=True)
    next(c for c in d["calibrations"] if c["calibration_id"] == pi["calibration_id"])["status"] = "failed"
    assert any("usable with a calibration that is not ok" in p for p in check_references(d))


def test_j4_indicative_value_as_target_or_constraint(doc):
    d = copy.deepcopy(doc)
    pi, p = _usable(d, role="constraint")
    p["reliability_class"] = "indicative"
    assert any(f"indicative value used as {pi['role']}" in x for x in check_references(d))


def test_j5_target_from_an_unverified_norm(doc):
    d = copy.deepcopy(doc)
    pi, p = _usable(d, role="target")
    p["norm_range"] = {"kind": "interval", "low": -2.0, "high": 2.0, "unit": p["unit"], "source_id": "x", "verified": False}
    assert any("target from an unverified norm" in x for x in check_references(d))


# --- C3: the parity threshold itself is 0.98 ---------------------------------------------------------------------
def _frontal(iid="img_f"):
    s = ImageState(NormalizedImage(iid, np.full((40, 60, 3), 128, np.uint8), "0" * 64),
                   ViewPrediction("eo_frontal_smile", 1.0, "model"))
    s.qc = QCResult(0.9, "good", [], [], [])
    return s


@pytest.mark.parametrize("posterior,expected", [(0.95, "undetermined"), (0.975, "undetermined"), (0.985, "mirrored")])
def test_c3_parity_needs_posterior_0_98(posterior, expected):
    ev = ParityEvidence()
    ev.add("img_f", "mirror_artifacts", float(np.log(posterior / (1 - posterior))))
    d = decide_parity([_frontal()], ev, {"eo_frontal_smile"})
    assert d["img_f"].value == expected


# --- E4: a planner input with a pitch limit -------------------------------------------------------------------
def _pose_state(yaw, pitch):
    s = ImageState(NormalizedImage("img_a", np.zeros((10, 10, 3), np.uint8), "0" * 64),
                   ViewPrediction("eo_frontal_lips_apart", 1.0, "doctor"))
    s.parity = ParityDecision("direct", 1.0, ["doctor"])
    s.head_pose = HeadPose(yaw, pitch, 0.0, 1.0, "model")
    return s


@pytest.mark.parametrize("pitch,blocked", [(4.9, False), (5.1, True), (-5.1, True)])
def test_e4_incisor_display_target_respects_the_pitch_limit(cfg, pitch, blocked):
    p = ParameterResult("p_x", "rest.incisor_display", "determined", "mm", value=2.0, value_ci95=(1.5, 2.5),
                        confidence=0.9, calibration_id="cal_1", source_image_ids=["img_a"])
    pi = build_planner_inputs([p], [_pose_state(0.0, pitch)], cfg)[0]
    assert ("HEAD_POSE" in pi.blocking_reasons) is blocked


# --- O4: the photo-vs-scan midline needs a verified occlusion ---------------------------------------------------
def test_o4_midline_cross_check_needs_verified_occlusion(cfg):
    p = ParameterResult("p_46", "occlusion.midline.lower_to_upper_offset", "determined", "mm", value=0.0,
                        value_ci95=(-0.3, 0.3), confidence=0.9, calibration_id="cal_1", source_image_ids=["img_io"])
    for verified, expected in ((False, 0), (None, 0), (True, 1)):
        facts = ScanFacts(scan_id="S", occlusion_verified=verified, lower_to_upper_midline_mm=-3.0)
        assert len(midline_photo_scan([p], facts, cfg)) == expected


# --- V4c: a flip decided from evidence moves the points with the pixels ------------------------------------------
class _MirrorFlaggingViewModel:
    name, version = "fake_view_model", "0.0.1"

    def predict(self, image):
        return ViewPrediction("io_buccal", 0.99, source="model", visible_side="right", side_confidence=0.99,
                              arch="both", mirror_artifacts_llr=8.0)


def test_v4c_flip_from_evidence_mirrors_the_points():
    si = synthetic_image("io_frontal_occlusion", "img_b", px_per_mm=14, center=(600, 500), size=(1200, 900), seed=7)
    ann = ImageAnnotation(view=None, parity=None)                     # points as placed on the image as shown
    for name, lm in si.state.landmarks.items():
        ann.landmarks[name] = (lm.x, lm.y, {"sigma_px": 1.5, "visibility": "visible"})
    case = CaseInput(case_id="case_v4c", images=[ImageInput(encode_jpeg(si), "b.jpg", image_id="img_b")],
                     annotations={"img_b": ann})
    res = run_case(case, providers=Providers(view_model=_MirrorFlaggingViewModel()))
    img = res.result["images"][0]
    assert img["parity"]["value"] == "mirrored" and img["flip_applied"] is True
    w = img["normalization"]["width"]
    got = {lm["name"]: (lm["x"], lm["y"]) for lm in img["landmarks"]}
    for name, lm in si.state.landmarks.items():
        assert got[mirror_name(name)] == pytest.approx(((w - 1) - lm.x, lm.y), abs=0.02)


# --- T4 (audit P2-01): days count from the patient's anchor, never from the photo's own date ------------------------
def test_t4_a_photo_date_is_never_turned_into_days():
    si = synthetic_image("eo_frontal_smile", "img_s", seed=1)
    img = si.state.image
    img.capture_time = datetime(2090, 1, 11, 10, 0)                  # synthetic dates (repository rule)
    case = CaseInput(case_id="case_t4", images=[ImageInput(b"", "s.jpg", image_id="img_s", normalized=img)])
    image = run_case(case).result["images"][0]
    assert image["days_from_anchor"] is None and "days_from_first_scan" not in image
    case.images[0].capture_day = 12                                  # given with the photo (import's manifest, API)
    assert run_case(case).result["images"][0]["days_from_anchor"] == 12


@pytest.mark.parametrize("old", [{"first_scan_date": "2090-01-01"}, {"timepoint": {"days_from_first_scan": 0}},
                                 {"image": {"capture_day": 0}}, {"scan": {"scan_day": 0}}])
def test_t4_fields_that_counted_from_the_first_scan_are_refused(tmp_path, old):
    from photoanalysis.cli import main
    from photoanalysis.testing import write_case_folder

    write_case_folder(tmp_path, {"img_s": synthetic_image("eo_frontal_smile", "img_s", seed=1)},
                      scan={"id": "S_upper", "widths_mm": {11: 8.6, 21: 8.6, "sigma": 0.05}})
    import yaml
    spec = yaml.safe_load((tmp_path / "case.yaml").read_text(encoding="utf-8"))
    if "image" in old:
        spec["images"][0].update(old["image"])
    elif "scan" in old:
        spec["scan"].update(old["scan"])
    elif "timepoint" in old:
        spec["timepoint"].update(old["timepoint"])
    else:
        spec.update(old)
    (tmp_path / "case.yaml").write_text(yaml.safe_dump(spec), encoding="utf-8")
    assert main(["analyze", str(tmp_path), "--out", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out" / "result.json").exists()


# --- M1: a line removed from the middle of the access log ---------------------------------------------------------
def test_m1_removed_line_breaks_the_chain(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    for n in range(4):
        log.record({"user_id": "dr_1", "role": "doctor"}, "analysis.read", f"a_{n}")
    assert log.verify() == []
    lines = log.path.read_text(encoding="utf-8").splitlines()
    log.path.write_text("\n".join(lines[:1] + lines[2:]) + "\n", encoding="utf-8")
    assert any("chain broken" in p for p in log.verify())


# --- L4: the norm table is the one recorded with its sources -----------------------------------------------------
# A norm changes only together with this table and its source (repository rule 6: no invented norms). Every
# entry still ships with verified: false - the doctor checks it against the source first (spec 6.2).
NORMS_ADULT_EU_V1 = {
    "smile.midline.upper_to_facial_offset": ("interval", -2.0, 2.0, "mm", "johnston_1999"),
    "smile.occlusal_cant.interpupillary": ("interval", -4.0, 4.0, "deg", "padwa_1997"),
    "rest.incisor_display": ("interval", 1.0, 5.0, "mm", "bergman_1999"),
    "smile.incisor_display_ratio": ("interval", 0.75, 1.0, "ratio", "tjan_1984"),
    "smile.gingival_display": ("interval", 1.0, 2.0, "mm", "statpearls_gingival_display"),
    "smile.arc": ("categorical", None, None, "category", "sarver_2001"),
    "rest.upper_lip_length": ("interval", 19.0, 22.0, "mm", "arnett_bergman_1993"),
    "rest.interlabial_gap": ("interval", 1.0, 5.0, "mm", "arnett_bergman_1993"),
}


def test_l4_norm_limits_are_the_recorded_ones(cfg):
    raw = yaml.safe_load((cfg.root / "norms" / "profiles.yaml").read_text(encoding="utf-8"))["profiles"]
    entries = raw["adult_eu_v1"]["entries"]
    got = {k: (e["kind"], e.get("low"), e.get("high"), e["unit"], e["source_id"]) for k, e in entries.items()}
    assert got == NORMS_ADULT_EU_V1
    assert all(e["verified"] is False for p in raw.values() for e in (p.get("entries") or {}).values())


# --- P1-10: the overlay names the patient's sides --------------------------------------------------------------
@pytest.mark.parametrize("lang,right,left", [("uk", "П", "Л"), ("en", "R", "L")])
def test_overlay_names_the_patients_sides_on_frontal_views(tmp_path, lang, right, left):
    import re

    case, _ = synthetic_case()
    case.language = lang
    res = run_case(case, out_dir=tmp_path)
    smile = next(o for o in res.result["overlays"] if o["image_id"] == "img_smile")
    svg = (tmp_path / smile["uri"]).read_text(encoding="utf-8")
    labels = {m.group(2): float(m.group(1)) for m in re.finditer(r'<text x="([\d.]+)"[^>]*><title>[^<]*</title>([^<]+)</text>', svg)}
    width = next(i for i in res.result["images"] if i["image_id"] == "img_smile")["normalization"]["width"]
    assert labels[right] < width / 2 < labels[left]          # the patient's right on the left of the image


def test_no_side_marks_without_a_known_parity(tmp_path):
    from photoanalysis.report.overlays import _side_marks

    s = _frontal()
    s.parity = ParityDecision("undetermined", 0.5, [])
    assert _side_marks(s, "uk") == []
    s.parity = ParityDecision("direct", 1.0, ["doctor"])
    assert len(_side_marks(s, "uk")) == 2
