"""Edge-case suite (stage 0): catalogue, case generators, judging, scoring, and a run through the pipeline."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial import cKDTree

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.synth import generate_jaw
from dentalseg import edgesuite as es

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def base():
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(5))
    return es.Scan("SYNTHA01_lower", "lower", V, F, class_to_fdi(cls, "lower"))


class Oracle:
    """Gives each vertex the positional class of the nearest vertex of a reference scan, named for the stated jaw
    as the network's classes are (no network)."""

    def __init__(self, V, classes):
        self.tree, self.cls = cKDTree(V), np.asarray(classes)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        frame = estimate_frame(V, F)
        lab = class_to_fdi(self.cls[self.tree.query(V)[1]], jaw)
        teeth = [{"fdi": int(c), "name": "", "n_vertices": int((lab == c).sum()), "confidence": 0.99,
                  "needs_review": False} for c in np.unique(lab) if c]
        return {"labels": lab, "frame": frame,
                "report": {"teeth": teeth, "flags": [], "auto_fixes": [], "orientation": dict(frame.quality)}}


def test_catalogue_matches_the_requirement_data():
    spec = importlib.util.spec_from_file_location("reqdata", REPO / "docs" / "phase0" / "tools" / "reqdata.py")
    rd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rd)
    cat = es.load_catalogue()
    assert list(cat) == [r[0] for r in rd.EC_ROWS]
    assert all(cat[r[0]] == dict(zip(rd.EC_COLUMNS, r)) for r in rd.EC_ROWS)    # build_docs.py keeps them in sync


def test_mirror_fdi():
    assert es.mirror_fdi([11, 21, 31, 47, 18, 0, 255, 99]).tolist() == [21, 11, 41, 37, 28, 0, 255, 99]


def test_generators(base):
    n = len(base.V)
    units = es.gen_units(base)
    assert [c.info["unit"] for c in units] == ["cm", "inch", "m", "um"] and np.allclose(units[0].V * 10, base.V)
    m = es.gen_mirror(base)[0]
    assert np.array_equal(m.gt, es.mirror_fdi(base.gt)) and np.array_equal(m.F[:, 1], base.F[:, 2])
    j = es.gen_jaw_swap(base)[0]
    assert j.case_id.endswith("_upper") and j.info["true_jaw"] == "lower"
    sub = es.gen_density(base, decimate_to=len(base.F) // 2)
    assert sub[0].kind == "subdivide" and len(sub[0].F) == 4 * len(base.F)
    assert np.array_equal(sub[0].V[:n], base.V) and (sub[0].vertex_of_base[n:] == -1).all()
    assert sub[1].kind == "decimate" and len(sub[1].F) <= len(base.F) // 2 + 10
    for c in es.gen_crop(base):
        assert np.array_equal(c.V, base.V[c.vertex_of_base]) and np.array_equal(c.gt, base.gt[c.vertex_of_base])
    fz = es.gen_fuzz(base, np.random.default_rng(0))
    assert [c.kind for c in fz] == ["holes", "double", "flipped", "debris", "fin"]
    for c in fz:
        assert np.array_equal(c.V[:n], base.V) and (c.vertex_of_base[:n] == np.arange(n)).all()
    assert len(fz[0].F) < len(base.F) and len(fz[1].F) > len(base.F) and len(fz[4].F) == len(base.F) + 1
    imp = es.gen_impression(base)[0]
    assert np.array_equal(imp.F[:, 2], base.F[:, 1])
    assert all(c.case_id.split("_")[0].isalnum() for c in units + [m, j] + sub + fz + [imp])


def _doc(labels, flags=(), scale=1.0, unit="mm", repairs=(), partial=False):
    return {"labels": list(map(int, labels)), "mesh": {"scale_to_mm": scale, "units_detected": unit},
            "scene": {"partial": partial},
            "quality": {"flags": [{"code": c, "severity": "refuse" if c == "unusual_arch_size" else "review"}
                                  for c in flags], "repairs": list(repairs)}}


def test_tooth_check_counts_and_lists_extra_teeth(base):
    """Pod run 2-3: the scorer lists extra teeth as codes ("32 33 34 35"). The check stopped on two or more and
    reported a single code as a count ("extra teeth 27")."""
    gum = np.flatnonzero(base.gt == 0)
    two = base.gt.copy()
    two[gum[:60]], two[gum[60:120]] = 11, 21                 # codes of the other jaw: extra teeth on a lower jaw
    t = es.tooth_check(base.V, base.F, base.gt, two)
    assert not t["ok"] and t["extra"] == 2 and t["extra_codes"] == [11, 21]
    one = base.gt.copy()
    one[gum[:60]] = 27
    t = es.tooth_check(base.V, base.F, base.gt, one)
    assert not t["ok"] and t["extra"] == 1 and t["extra_codes"] == [27]
    t = es.tooth_check(base.V, base.F, base.gt, base.gt)
    assert t["ok"] and t["extra"] == 0 and t["extra_codes"] == []


def test_judging(base):
    n = len(base.V)
    u = es.gen_units(base)[0]
    assert es.judge(u, _doc(base.gt, scale=10.0, unit="cm"))["outcome"] == "pass"
    assert es.judge(u, _doc(base.gt))["outcome"] == "fail_silent"                       # wrong scale accepted
    assert es.judge(u, _doc([], flags=["unusual_arch_size"]))["outcome"] == "pass"
    j = es.gen_jaw_swap(base)[0]
    assert es.judge(j, _doc(base.gt, flags=["jaw_label_unverified"]))["outcome"] == "pass"
    assert es.judge(j, _doc(base.gt))["outcome"] == "fail_silent"
    m = es.gen_mirror(base)[0]
    bdoc = _doc(base.gt)
    assert es.judge(m, _doc(es.mirror_fdi(base.gt)), bdoc)["outcome"] == "pass"
    assert es.judge(m, _doc(base.gt), bdoc)["outcome"] == "fail_silent"
    assert es.judge(m, _doc(base.gt, flags=["numbering_uncertain"]), bdoc)["outcome"] == "fail_flagged"
    holes = es.gen_fuzz(base, np.random.default_rng(1))[0]
    lab = base.gt.copy()
    lab[:10] = 255
    assert es.judge(holes, _doc(lab), bdoc)["outcome"] == "fail_silent"                 # deleted without a log
    assert es.judge(holes, _doc(lab, repairs=[{"op": "hole"}]), bdoc)["outcome"] == "pass"
    assert es.judge(holes, _doc(base.gt[:-1]), bdoc)["outcome"] == "fail_silent"        # index contract broken
    assert es.judge(holes, _doc([], flags=["unusual_arch_size"]), bdoc)["outcome"] == "fail_flagged"
    real = es.slice_cases("EC-01", [base], "teeth_11_13")[0]
    wrong = base.gt.copy()
    wrong[wrong == 33] = 34
    wrong[wrong == 34] = 34
    assert es.judge(real, _doc(base.gt))["outcome"] == "pass"
    assert es.judge(real, _doc(wrong))["outcome"] == "fail_silent"
    assert es.judge(real, _doc(wrong, flags=["numbering_uncertain"]))["outcome"] == "fail_flagged"
    assert es.judge(real, _doc(wrong, flags=["orientation_uncertain"]))["outcome"] == "fail_silent"   # EC-01: only numbering_uncertain
    imp = es.gen_impression(base)[0]
    assert es.judge(imp, _doc(base.gt))["outcome"] == "fail_silent"
    assert es.judge(imp, _doc(base.gt, flags=["orientation_uncertain"]))["outcome"] == "fail_flagged"
    assert n == len(holes.V)


def test_scoring_statuses():
    rows = ([{"ec": "EC-24", "outcome": "pass"}] * 100 + [{"ec": "EC-25", "outcome": "pass"}] * 18
            + [{"ec": "EC-25", "outcome": "fail_silent"}] * 2 + [{"ec": "EC-27", "outcome": "pass"}] * 3
            + [{"ec": "EC-07", "outcome": "pass"}] * 3 + [{"ec": "EC-07", "outcome": "not_scored"}])
    sc = {s["ec"]: s for s in es.score(rows)}
    assert sc["EC-24"]["status"] == "pass"
    assert sc["EC-25"]["status"] == "fail" and sc["EC-25"]["fail_silent"] == 2       # k_silent 1
    assert sc["EC-27"]["status"] == "scored by another threshold"
    assert sc["EC-07"]["status"].startswith("unscored") and sc["EC-07"]["not_scored"] == 1


def test_run_through_the_pipeline(tmp_path):
    # no missing teeth and no third molars: the nearest-vertex oracle is then mirror-equivariant per tooth
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(7), missing_prob=0.0, third_molar_prob=0.0)
    base = es.Scan("SYNTHB01_lower", "lower", V, F, class_to_fdi(cls, "lower"))
    oracle = Oracle(V, cls)
    rng = np.random.default_rng(2)
    cases = es.gen_mirror(base) + es.gen_jaw_swap(base) + es.gen_units(base)[:1] + es.gen_fuzz(base, rng)[:2] \
        + es.slice_cases("EC-01", [base], "teeth_11_13")
    rows = es.run_cases(cases, oracle, tmp_path, base_scans={base.name: base}, log=lambda *_: None)
    got = {r["kind"]: r for r in rows}
    assert got["mirror"]["outcome"] == "pass", got["mirror"]["detail"]
    assert got["identity" if "identity" in got else "teeth_11_13"]["outcome"] == "pass"
    assert got["units"]["outcome"] == "pass", got["units"]["detail"]
    # the oracle's result has no prediction features: the jaw check cannot run and leaves the name unverified
    assert got["jaw_swap"]["outcome"] == "pass" and "jaw_label_unverified" in got["jaw_swap"]["flags"]
    assert got["holes"]["outcome"] in es.OUTCOMES and got["double"]["outcome"] in es.OUTCOMES
    scores = es.score(rows)
    es.write_report(rows, scores, tmp_path / "report", "synthetic")
    md = (tmp_path / "report" / "edge_suite.md").read_text()
    assert "| EC-24 |" in md and "unscored" in md and (tmp_path / "report" / "edge_suite.csv").exists()
    assert not list((tmp_path / "meshes").glob("*.ply"))            # generated meshes are not kept


def test_build_cases_from_real_scans_and_slices(tmp_path):
    from alignerseg.io import save_ply, write_labels_json
    from dentalseg.bench import scan_sources

    names = []
    for k in range(3):
        V, F, cls, _ = generate_jaw("upper", np.random.default_rng(10 + k))
        n = f"REAL{k:04d}_upper"
        save_ply(tmp_path / f"{n}.ply", V, F)
        write_labels_json(tmp_path / f"{n}.json", class_to_fdi(cls, "upper"), "upper", id_patient=n.split("_")[0])
        names.append(n)
    sources = scan_sources([tmp_path])
    slices = {"teeth_11_13": names[:2], "third_molars": names[2:]}
    cases, need = es.build_cases(["EC-24", "EC-01", "EC-02", "EC-36"], sources, slices, names, seed=0,
                                 per_ec={"EC-24": 2}, log=lambda *_: None)
    kinds = [(c.ec, c.kind) for c in cases]
    assert kinds.count(("EC-24", "units")) == 8 and kinds.count(("EC-24", "mirror")) == 2
    assert [c.case_id for c in cases if c.ec == "EC-01"] == names[:2]
    assert [c.ec for c in cases].count("EC-02") == 1 and set(need) <= set(names) and len(need) == 2
    assert all(c.gt is not None for c in cases if c.ec in ("EC-01", "EC-02"))
