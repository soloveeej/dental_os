"""Mesh defects (IN-11, EC-23): findings, safe repairs, the index contract through the pipeline."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.spatial import cKDTree

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import edgesuite as es
from dentalseg import pipeline as pl
from dentalseg import repair
from dentalseg.validate import validate


@pytest.fixture(scope="module")
def base():
    V, F, cls, _ = generate_jaw("upper", np.random.default_rng(11))
    return es.Scan("REPAIR01_upper", "upper", V, F, class_to_fdi(cls, "upper")), cls


def _ops(insp):
    return {r["op"]: r["count"] for r in insp.repairs}


def test_clean_mesh_has_no_findings(base):
    s, _ = base
    insp = repair.inspect_mesh(s.V, s.F)
    assert insp.repairs == [] and insp.components == {"count": 1, "dropped": []} and len(insp.unlabelled) == 0
    assert np.array_equal(insp.faces, s.F)


def test_each_defect_is_found_and_logged(base):
    s, _ = base
    n = len(s.V)
    fz = {c.kind: c for c in es.gen_fuzz(s, np.random.default_rng(4))}
    holes = repair.inspect_mesh(fz["holes"].V, fz["holes"].F)
    assert _ops(holes)["holes_found"] >= 1 and _ops(holes)["unreferenced_vertices_unlabelled"] == len(holes.unlabelled) > 0
    double = repair.inspect_mesh(fz["double"].V, fz["double"].F)
    assert _ops(double)["possible_double_surface_faces"] > 0
    flipped = repair.inspect_mesh(fz["flipped"].V, fz["flipped"].F)
    assert _ops(flipped)["faces_reoriented"] == fz["flipped"].info["faces_flipped"]
    assert np.array_equal(flipped.faces, s.F)                       # the patch is wound back
    debris = repair.inspect_mesh(fz["debris"].V, fz["debris"].F)
    assert debris.components["count"] == 2 and debris.components["dropped"][0]["faces"] == 4
    assert sorted(debris.unlabelled.tolist()) == list(range(n, n + 4))
    fin = repair.inspect_mesh(fz["fin"].V, fz["fin"].F)
    assert _ops(fin)["non_manifold_edges_found"] == 1
    dup = repair.inspect_mesh(s.V, np.concatenate([s.F, s.F[:7], [[0, 0, 1]]]))
    assert _ops(dup)["duplicate_faces_skipped"] == 7 and _ops(dup)["degenerate_faces_skipped"] == 1


def test_reorient_flips_the_minority_of_each_component():
    F = np.array([[0, 1, 2], [2, 1, 3], [2, 3, 4], [5, 6, 7]])     # a strip of three faces + a separate face
    bad = F.copy()
    bad[1] = bad[1][[0, 2, 1]]
    out, n_flip, still = repair.reorient(bad)
    assert n_flip == 1 and still == 0 and np.array_equal(out, F)


class TruthModel:
    """Positional classes of the nearest vertex of the clean scan (no network)."""

    def __init__(self, V, cls):
        self.tree, self.cls = cKDTree(V), cls

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        frame = estimate_frame(V, F)
        lab = class_to_fdi(self.cls[self.tree.query(V)[1]], jaw)
        teeth = [{"fdi": int(c), "name": "", "n_vertices": int((lab == c).sum()), "confidence": 0.99,
                  "needs_review": False} for c in np.unique(lab) if c]
        return {"labels": lab, "frame": frame,
                "report": {"teeth": teeth, "flags": [], "auto_fixes": [], "orientation": dict(frame.quality)}}


def test_pipeline_keeps_the_index_contract_and_logs_repairs(base, tmp_path):
    s, cls = base
    model = TruthModel(s.V, cls)
    fz = {c.kind: c for c in es.gen_fuzz(s, np.random.default_rng(6))}
    for kind in ("holes", "debris"):
        c = fz[kind]
        p = tmp_path / f"{c.case_id}.ply"
        save_ply(p, c.V, c.F)
        doc = pl.predict_scan(model, p, tmp_path / "out", scan_id=c.case_id)
        assert validate(doc)[0] == [] and len(doc["labels"]) == len(c.V)
        ops = {r["op"] for r in doc["quality"]["repairs"]}
        lab = np.asarray(doc["labels"])
        if kind == "holes":
            assert "holes_found" in ops and "unreferenced_vertices_unlabelled" in ops
            insp = repair.inspect_mesh(c.V, c.F)
            assert (lab[insp.unlabelled] == 255).all()
        else:
            assert doc["mesh"]["components"]["count"] == 2 and len(doc["mesh"]["components"]["dropped"]) == 1
            assert (lab[len(s.V):] == 255).all() and doc["mesh"]["null_reasons"]["vertex_map"] == "not_applicable"
