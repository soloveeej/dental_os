"""Prediction pipeline: candidate poses (IN-13), refusals as documents (NFR-21, IN-07, IN-06), declared
units, STL weld check, scene v0, and one run of the real teeth3ds_v1 model on a synthetic arch."""

import json
import struct
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import pipeline as pl
from dentalseg.validate import validate

ROOT = Path(__file__).resolve().parents[2]
CKPT = ROOT / "models" / "teeth3ds_v1.pt"


class FakeModel:
    """Returns the true labels; confidence and orientation cues per pose are scripted."""

    def __init__(self, V, F, fdi, conf, front_agree=True, occlusal_uncertain=False):
        self.fdi, self.conf = fdi, conf
        self.frame = estimate_frame(V, F)
        self.front_agree, self.occl = front_agree, occlusal_uncertain
        self.calls = []

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        pose = "anterior_flipped" if flip_anterior else "occlusal_flipped" if flip_occlusal else "as_estimated"
        self.calls.append(pose)
        self.frame.quality = dict(self.frame.quality, front_checks_agree=self.front_agree,
                                  occlusal_uncertain=self.occl, occlusal_method="normal_sum")
        teeth = [{"fdi": int(c), "name": "", "n_vertices": int((self.fdi == c).sum()), "confidence": self.conf[pose],
                  "needs_review": False} for c in np.unique(self.fdi) if c]
        rep = {"teeth": teeth, "flags": [], "auto_fixes": [], "orientation": dict(self.frame.quality)}
        return {"labels": self.fdi.copy(), "report": rep, "frame": self.frame}


@pytest.fixture(scope="module")
def jaw(tmp_path_factory):
    d = tmp_path_factory.mktemp("scans")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    fdi = class_to_fdi(cls, "lower")
    save_ply(d / "AAAAAAAA_lower.ply", V, F)
    save_ply(d / "BBBBBBBB_lower.ply", V / 10.0, F)          # the same arch exported in cm
    small = F[: 900]
    used = np.unique(small)
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    save_ply(d / "CCCCCCCC_lower.ply", V[used], remap[small])     # 900 faces: below the accepted range
    return d, V, F, fdi


def _write_stl(path, V, F, nudge=False):
    soup = V[F].astype(np.float32)
    if nudge:                                   # one corner 0.9e-6 mm from its twin, around x = 0
        soup[0, 0] = soup[1, 1] = (0.0, 7.0, 3.0)
        soup[0, 0, 0], soup[1, 1, 0] = np.float32(-1.3e-6), np.float32(-0.4e-6)
    rec = np.zeros(len(soup), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["v"] = soup
    with open(path, "wb") as fh:
        fh.write(b"test".ljust(80, b" "))
        fh.write(struct.pack("<I", len(soup)))
        fh.write(rec.tobytes())


def _codes(doc):
    return [f["code"] for f in doc["quality"]["flags"]]


def test_agreeing_cues_use_one_pose(jaw, tmp_path):
    d, V, F, fdi = jaw
    m = FakeModel(V, F, fdi, {"as_estimated": 0.9})
    doc = pl.predict_scan(m, d / "AAAAAAAA_lower.ply", tmp_path)
    assert m.calls == ["as_estimated"] and validate(doc)[0] == []
    o = doc["frames"]["orientation"]
    assert o["candidate_poses"] == 1 and o["cues_agree"] and not o["uncertain"]
    assert doc["meta"]["status"] == "auto" and doc["mesh"]["units_detected"] == "mm"
    assert doc["scene"]["scene_type"] == "open_scan" and not doc["scene"]["partial"]
    assert (tmp_path / "AAAAAAAA_lower.json").exists() and (tmp_path / "AAAAAAAA_lower.v1.json").exists()


def test_disagreeing_cue_keeps_the_clearly_better_pose(jaw, tmp_path):
    d, V, F, fdi = jaw
    m = FakeModel(V, F, fdi, {"as_estimated": 0.60, "anterior_flipped": 0.95}, front_agree=False)
    doc = pl.predict_scan(m, d / "AAAAAAAA_lower.ply", tmp_path)
    assert m.calls == ["as_estimated", "anterior_flipped"] and validate(doc)[0] == []
    o = doc["frames"]["orientation"]
    assert o["candidate_poses"] == 2 and not o["cues_agree"] and not o["uncertain"]
    fl = next(f for f in doc["quality"]["flags"] if f["code"] == "orientation_uncertain")
    assert fl["severity"] == "review" and "anterior flipped" in fl["reason"]
    assert doc["meta"]["deferred_reason"] is None


def test_no_clearly_better_pose_defers_the_scan(jaw, tmp_path):
    d, V, F, fdi = jaw
    m = FakeModel(V, F, fdi, {"as_estimated": 0.90, "anterior_flipped": 0.88, "occlusal_flipped": 0.20},
                  front_agree=False, occlusal_uncertain=True)
    doc = pl.predict_scan(m, d / "AAAAAAAA_lower.ply", tmp_path)
    assert m.calls == ["as_estimated", "anterior_flipped", "occlusal_flipped"] and validate(doc)[0] == []
    assert doc["frames"]["orientation"]["uncertain"] and doc["frames"]["orientation"]["candidate_poses"] == 3
    assert doc["meta"]["deferred_reason"] == "orientation_uncertain" and "deferred" in doc["tags"]
    assert "orientation_uncertain" in _codes(doc)


def test_refusals_are_valid_documents(jaw, tmp_path):
    d, V, F, fdi = jaw
    m = FakeModel(V, F, fdi, {"as_estimated": 0.9})
    small = pl.predict_scan(m, d / "CCCCCCCC_lower.ply", tmp_path)
    cm = pl.predict_scan(m, d / "BBBBBBBB_lower.ply", tmp_path)
    assert m.calls == []                                     # the model never ran
    for doc, code in ((small, "face_count_out_of_range"), (cm, "unusual_arch_size")):
        assert validate(doc)[0] == []
        assert set(doc["labels"]) == {255} and doc["teeth"] == []
        flag = next(f for f in doc["quality"]["flags"] if f["code"] == code)
        assert flag["severity"] == "refuse"
        assert doc["mesh"]["units_detected"] is None and doc["mesh"]["scale_to_mm"] is None
    assert "declare the unit" in next(f["reason"] for f in cm["quality"]["flags"] if f["code"] == "unusual_arch_size")
    v1 = json.loads((tmp_path / "BBBBBBBB_lower.v1.json").read_text())
    assert set(v1["labels"]) == {99}                         # 255 -> 99: never trains, never scores


def test_declared_units_rescale_and_flag(jaw, tmp_path):
    d, V, F, fdi = jaw
    m = FakeModel(V, F, fdi, {"as_estimated": 0.9})
    doc = pl.predict_scan(m, d / "BBBBBBBB_lower.ply", tmp_path, units="cm")
    assert validate(doc)[0] == []
    assert doc["mesh"]["units_detected"] == "cm" and doc["mesh"]["scale_to_mm"] == 10.0 and doc["mesh"]["rescaled"]
    codes = [f["code"] for f in doc["quality"]["flags"]]
    assert "units_declared" in codes and "rescaled_units" not in codes          # G-20: one flag per fact
    flag = next(f for f in doc["quality"]["flags"] if f["code"] == "units_declared")
    assert flag["severity"] == "review" and "stated by the user: cm (scale 10 to mm)" in flag["reason"]
    mm = pl.predict_scan(m, d / "AAAAAAAA_lower.ply", tmp_path / "mm", units="mm")
    assert not mm["mesh"]["rescaled"] and "units_declared" in [f["code"] for f in mm["quality"]["flags"]]
    t = doc["teeth"][0]
    assert np.allclose(t["centroid"], V[fdi == t["code"]].mean(0), atol=1e-3)     # coordinates back in mm


def test_stl_weld_check(jaw, tmp_path):
    d, V, F, fdi = jaw
    _write_stl(tmp_path / "DDDDDDDD_lower.stl", V, F)
    _write_stl(tmp_path / "EEEEEEEE_lower.stl", V, F, nudge=True)
    for name, flagged in (("DDDDDDDD_lower", False), ("EEEEEEEE_lower", True)):
        from alignerseg.io import load_mesh
        mesh = load_mesh(tmp_path / f"{name}.stl")
        labels = fdi[: len(mesh.vertices)] if len(mesh.vertices) <= len(fdi) else np.r_[fdi, np.zeros(len(mesh.vertices) - len(fdi), int)]
        m = FakeModel(mesh.vertices, mesh.faces, labels, {"as_estimated": 0.9})
        doc = pl.predict_scan(m, tmp_path / f"{name}.stl", tmp_path / "out")
        assert validate(doc)[0] == [] and doc["mesh"]["welded"]
        assert ("weld_ambiguous" in _codes(doc)) == flagged


def test_partial_scan_scene(jaw, tmp_path):
    d, V, F, fdi = jaw
    keep = (V[F].mean(1)[:, 0] > 0)
    Fh = F[keep]
    used = np.unique(Fh)
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    Vh, Fh, fh = V[used], remap[Fh], fdi[used]
    save_ply(tmp_path / "FFFFFFFF_lower.ply", Vh, Fh)
    if len(Fh) < pl.FACE_RANGE[0]:
        pytest.skip("half arch below the face-count range")
    doc = pl.predict_scan(FakeModel(Vh, Fh, fh, {"as_estimated": 0.9}), tmp_path / "FFFFFFFF_lower.ply", tmp_path)
    assert validate(doc)[0] == []
    assert doc["scene"]["partial"] and doc["scene"]["scene_type"] == "partial" and "partial_scan" in _codes(doc)


@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
def test_real_model_on_a_synthetic_arch(jaw, tmp_path):
    from alignerseg.infer import Predictor

    d, V, F, fdi = jaw
    pred = Predictor(CKPT, device="cpu")
    meta = pl.model_info(pred, CKPT)
    doc = pl.predict_scan(pred, d / "AAAAAAAA_lower.ply", tmp_path, model_meta=meta)
    assert validate(doc)[0] == []
    assert doc["provenance"]["model"]["name"] == "teeth3ds_v1" and len(doc["provenance"]["model"]["sha256"]) == 64
    assert len(doc["teeth"]) >= 5 and all(30 < t["code"] < 49 for t in doc["teeth"])
    assert doc["frames"]["side_table_version"] == "conv-1"
    v1 = json.loads((tmp_path / "AAAAAAAA_lower.v1.json").read_text())
    assert len(v1["labels"]) == len(V) and v1["meta"]["status"] == "auto"


def test_scan_id_must_be_anonymised_and_agree_with_the_jaw(jaw, tmp_path):
    d, V, F, fdi = jaw
    m = FakeModel(V, F, fdi, {"as_estimated": 0.9})
    raw = tmp_path / "Ivanov_scan_lower.ply"
    save_ply(raw, V, F)
    with pytest.raises(ValueError, match="anonymised"):
        pl.predict_scan(m, raw, tmp_path)
    doc = pl.predict_scan(m, raw, tmp_path, scan_id="BBBBBBBB_lower")
    assert doc["scan_id"] == "BBBBBBBB_lower" and m.calls == ["as_estimated"]


def test_a_jaw_that_contradicts_the_scan_id_gets_a_refusal_document(jaw, tmp_path):
    """Audit P1-05 (G-58): a refusal document, not an exception (NFR-21); the model never runs."""
    d, V, F, fdi = jaw
    m = FakeModel(V, F, fdi, {"as_estimated": 0.9})
    doc = pl.predict_scan(m, d / "AAAAAAAA_lower.ply", tmp_path, jaw="upper")
    assert m.calls == [] and validate(doc)[0] == []
    assert doc["jaw"] == "lower" and doc["teeth"] == [] and set(doc["labels"]) == {255}     # the scan id's jaw (R21)
    (flag,) = [f for f in doc["quality"]["flags"] if f["severity"] == "refuse"]
    assert flag["code"] == "jaw_label_conflict"
    assert "jaw given (upper) contradicts the scan id (lower)" in flag["reason"]
    assert (tmp_path / "AAAAAAAA_lower.json").exists() and (tmp_path / "AAAAAAAA_lower.v1.json").exists()
