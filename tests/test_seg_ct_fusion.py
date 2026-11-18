"""CONV-10 (dental-seg audit P2-11): dental-ct's fusion runs unchanged on dental-seg's output.

The dental-ct phantom pair: its scan crowns, moved by a rigid transform, are joined into one scan per jaw and put
through `dentalseg`'s pipeline with a stand-in network that returns the phantom's own labels;
`predict_scan(..., crowns=True)` writes crowns/<scan_id>_<FDI>.stl. The same crowns in the v1 layout (what
`alignerseg predict` writes; dental-ct's phantom writes it itself) are fused too. The packages meet only through
these files, as `docs/architecture.md` requires: the fusion of dental-seg's crowns equals the v1 path's, and both
recover the transform."""

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.io import save_ply
from dentalct.fusion import fuse, rotation_deg
from dentalct.qa import dentition as DQ
from dentalct.qa import orientation as OQ
from dentalct.synthetic import PhantomConfig, ios_crowns, make_phantom, random_rigid, write_ios_crowns
from dentalseg import pipeline as PL


class LabelsAsGiven:
    """A stand-in network: the phantom's own labels, so the test is about the files, not the segmentation."""

    def __init__(self, labels, V, F):
        self.labels, self.frame = labels, estimate_frame(V, F)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        teeth = [{"fdi": int(c), "confidence": 0.99} for c in np.unique(self.labels) if c]
        return {"labels": self.labels.copy(), "frame": self.frame,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}}


@pytest.fixture(scope="module")
def pair():
    ph = make_phantom(PhantomConfig(spacing=0.4))
    T = random_rigid(np.random.default_rng(7), 25, 30)
    qa = {"dentition": DQ.assess(ph.labels, "040Y"),           # an adult, the phantom's own orientation (as in
          "orientation": OQ.assess(ph.labels, study_kind="phantom", trust_phantom_id=True)}   # dental-ct's tests)
    return ph, T, ios_crowns(ph, transform=T), qa


def _scan(teeth):
    Vs, Fs, labels, off = [], [], [], 0
    for fdi, (V, F) in sorted(teeth.items()):
        Vs.append(V)
        Fs.append(F + off)
        labels.append(np.full(len(V), fdi))
        off += len(V)
    return np.vstack(Vs), np.vstack(Fs), np.concatenate(labels)


def test_the_fusion_of_dentalseg_crowns_equals_the_v1_path(pair, tmp_path):
    ph, T, crowns, qa = pair
    write_ios_crowns(crowns, tmp_path / "v1", "PH")
    for jaw, teeth in crowns.items():
        V, F, labels = _scan(teeth)
        mesh = tmp_path / "scans" / f"PHANTOMA_{jaw}.ply"
        save_ply(mesh, V, F)
        doc = PL.predict_scan(LabelsAsGiven(labels, V, F), mesh, tmp_path / "seg", crowns=True)
        assert not [f for f in doc["quality"]["flags"] if f["severity"] == "refuse"]
        assert len(list((tmp_path / "seg" / "crowns").glob(f"PHANTOMA_{jaw}_*.stl"))) == len(teeth)
    quiet = {"log": lambda *a: None, **qa}
    v1 = fuse(ph.labels, [tmp_path / "v1"], tmp_path / "out_v1", "PH", **quiet)
    seg = fuse(ph.labels, [tmp_path / "seg"], tmp_path / "out_seg", "PH", **quiet)
    for jaw in ("upper", "lower"):
        a, b = v1[jaw], seg[jaw]
        assert np.allclose(a["transform_scan_to_cbct"], b["transform_scan_to_cbct"], atol=1e-6), jaw
        assert a["crown_fit_median_mm"] == pytest.approx(b["crown_fit_median_mm"], abs=1e-6), jaw
        assert a["numbering_disagreements"] == b["numbering_disagreements"] == [], jaw
        E = np.array(b["transform_scan_to_cbct"]) @ T                    # the scan's move undone
        assert rotation_deg(E) < 0.4 and np.linalg.norm(E[:3, 3]) < 0.25, jaw
