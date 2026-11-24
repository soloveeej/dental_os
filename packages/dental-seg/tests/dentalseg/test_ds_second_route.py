"""G-49 (D-66, D-88): the optional second route. When a second network's numbering does not agree with the
pipeline's - by the measure of run 2-4: a pair of tooth regions with different numbers, a sizeable tooth only one
network found, or different poses - the scan gets the review flag second_route_disagrees, and
provenance.second_route names the network and its verdict (schema draft 5). Off by default."""

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import NUM_CLASSES, class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import cli
from dentalseg import document as dm
from dentalseg import pipeline as pl
from dentalseg.validate import validate

ROUTE = {"name": "cand_b", "sha256": "b" * 64, "licence_note": "Teeth3DS+ only (test)"}


class Net:
    """A stand-in network: the given positional classes per vertex, with what ``Predictor.predict`` returns for
    the numbering records (the decimated canonical mesh, the classes before renumbering, flag mode)."""

    def __init__(self, cls, jaw, V, F, fail=False):
        self.cls, self.jaw, self.fail, self.calls = np.asarray(cls), jaw, fail, 0
        self.frame = estimate_frame(V, F)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        self.calls += 1
        if self.fail:
            raise RuntimeError("the second network could not load")
        fdi = class_to_fdi(self.cls, self.jaw)
        a, b, c = self.cls[np.asarray(F)].T                    # the decimated mesh is labelled per face
        face = np.where(a == b, a, np.where(a == c, a, np.where(b == c, b, a)))
        probs = np.eye(NUM_CLASSES)[np.clip(face, 0, NUM_CLASSES - 1)]
        teeth = [{"fdi": int(c), "confidence": 0.95} for c in np.unique(fdi) if c]
        return {"labels": fdi.copy(), "frame": self.frame, "numbering": {"applied": False},
                "decimated": {"vertices": self.frame.apply(V), "faces": np.asarray(F), "classes": face.copy(),
                              "probs": probs, "classes_before_renumber": face.copy()},
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}}


@pytest.fixture(scope="module")
def arch(tmp_path_factory):
    d = tmp_path_factory.mktemp("arch")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    save_ply(d / "ROUTESAA_lower.ply", V, F)
    save_ply(d / "ROUTESCM_lower.ply", V / 10.0, F)          # the same arch in cm: refused (G-20)
    return d, V, F, np.asarray(cls)


def _run(arch, tmp_path, second_cls=None, fail=False, scan="ROUTESAA_lower.ply"):
    d, V, F, cls = arch
    main = Net(cls, "lower", V, F)
    second = None if second_cls is None and not fail else Net(cls if second_cls is None else second_cls,
                                                              "lower", V, F, fail=fail)
    doc = pl.predict_scan(main, d / scan, tmp_path, second=second, second_meta=dict(ROUTE) if second else None)
    assert validate(doc)[0] == []
    flags = [f for f in doc["quality"]["flags"] if f["code"] == pl.SECOND_ROUTE_FLAG]
    return doc, flags, second


def test_agreement_leaves_no_flag_and_names_the_route(arch, tmp_path):
    doc, flags, second = _run(arch, tmp_path, second_cls=arch[3])
    assert second.calls >= 1 and flags == []
    assert doc["provenance"]["second_route"] == {**ROUTE, "agrees": True}
    assert "second_route" not in doc["provenance"]["null_reasons"]


def test_different_numbers_are_flagged(arch, tmp_path):
    cls = arch[3].copy()
    a, b = cls == 4, cls == 5                                  # two neighbouring teeth swap numbers
    cls[a], cls[b] = 5, 4
    doc, flags, _ = _run(arch, tmp_path, second_cls=cls)
    assert len(flags) == 1 and flags[0]["severity"] == "review" and "numbers differently" in flags[0]["reason"]
    f4, f5 = (int(class_to_fdi(np.array([c]), "lower")[0]) for c in (4, 5))
    assert f"{f4}/{f5}" in flags[0]["reason"] and f"{f5}/{f4}" in flags[0]["reason"]   # pipeline/second, in FDI
    assert doc["provenance"]["second_route"]["agrees"] is False
    assert sorted(t["fdi"] for t in doc["teeth"]) == sorted(int(c) for c in np.unique(class_to_fdi(arch[3], "lower"))
                                                            if c)          # the pipeline's numbers are kept


def test_a_tooth_only_one_route_found_is_flagged(arch, tmp_path):
    cls = arch[3].copy()
    cls[cls == 7] = 0                                          # the second network misses a molar
    _, flags, _ = _run(arch, tmp_path, second_cls=cls)
    assert len(flags) == 1 and "one route only" in flags[0]["reason"]


def test_a_second_route_that_cannot_run_is_not_a_silent_pass(arch, tmp_path):
    doc, flags, _ = _run(arch, tmp_path, fail=True)
    assert len(flags) == 1 and "could not run" in flags[0]["reason"]
    assert doc["provenance"]["second_route"]["agrees"] is False


def test_off_by_default_refused_and_imported_say_why(arch, tmp_path):
    doc, flags, _ = _run(arch, tmp_path)
    assert flags == [] and doc["provenance"]["second_route"] is None
    assert doc["provenance"]["null_reasons"]["second_route"] == "not_requested"
    d, V, F, cls = arch
    second = Net(cls, "lower", V, F)
    ref = pl.predict_scan(Net(cls, "lower", V, F), d / "ROUTESCM_lower.ply", tmp_path / "r", second=second,
                          second_meta=dict(ROUTE))
    assert second.calls == 0 and ref["provenance"]["second_route"] is None
    assert ref["provenance"]["null_reasons"]["second_route"] == "not_applicable" and validate(ref)[0] == []
    imp = dm.from_v1({"jaw": "lower", "labels": class_to_fdi(cls, "lower").tolist(), "meta": {"status": "labeled"}},
                     V, F, scan_id="ROUTESIM_lower", frame=estimate_frame(V, F))
    assert imp["provenance"]["null_reasons"]["second_route"] == "not_applicable" and validate(imp)[0] == []


def test_the_cli_refuses_it_with_applied_renumbering(tmp_path, capsys):
    rc = cli.main(["predict", str(tmp_path), "--out", str(tmp_path / "out"), "--checkpoint", "missing.pt",
                   "--second-route", "missing_b.pt", "--renumber", "apply"])
    assert rc == 2 and "--renumber flag" in capsys.readouterr().out
