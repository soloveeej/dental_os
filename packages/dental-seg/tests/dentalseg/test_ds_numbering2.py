"""Numbering v2 (stage 4, D-63) on synthetic arches: records, exact rescoring, fitting, the modes, two routes, edge
rows. The arches are made-up geometry (fixtures), not anatomy: sizes per tooth type differ so that shape can tell
the types apart the way it does on real crowns."""

import json
import math

import numpy as np
import pytest

from alignerseg.fdi import NUM_CLASSES, class_to_fdi, fdi_to_class
from alignerseg.numbering import (FittedTerms, NumberingConfig, decide_numbering, decide_numbering_v2,
                                  renumber_teeth, tooth_features)
from dentalseg import numbering2 as n2
from dentalseg.bench import score_row

# made-up type sizes (mm) for the fixtures: mesiodistal, buccolingual, height; teeth 1..8
SIZES = {"upper": {"md": (8.5, 6.5, 7.5, 7.0, 6.5, 10.0, 9.0, 8.5), "bl": (7.0, 6.5, 8.0, 9.0, 9.0, 11.0, 10.5, 10.0),
                   "h": (10.5, 9.0, 10.0, 8.5, 7.5, 7.0, 6.5, 6.0)},
         "lower": {"md": (5.0, 5.5, 7.0, 7.0, 7.0, 11.0, 10.5, 10.0), "bl": (6.0, 6.0, 7.5, 7.5, 8.0, 10.5, 10.0, 9.5),
                   "h": (9.0, 9.5, 11.0, 8.5, 8.0, 7.5, 7.0, 6.5)}}
QUAD = {"upper": (1, 2), "lower": (3, 4)}


def arch(jaw, missing=(), present8=(), scale=1.0, noise=0.0, rng=None, open_space=True, nu=5, nv=4):
    """A 3D synthetic arch in the canonical frame: per tooth a dome-shaped patch (md along the arch, bl across, crown
    height in z), laid out along y = 30 - 0.035 x^2 from the midline; missing teeth leave a space (``open_space``).
    Third molars only where listed in ``present8``. Returns V, F, face classes, vertex FDI codes."""
    rng = rng or np.random.default_rng(0)
    xs = np.linspace(0, 70, 7001)
    ys = 30 - 0.035 * xs ** 2
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xs), np.diff(ys)))])
    V, F, lab, vfdi = [], [], [], []
    for side, quad in zip((-1, 1), QUAD[jaw]):
        pos = 0.15
        for tooth in range(1, 9):
            fdi = quad * 10 + tooth
            md, bl, h = (SIZES[jaw][k][tooth - 1] * scale * (math.exp(rng.normal(0, noise)) if noise else 1.0)
                         for k in ("md", "bl", "h"))
            if fdi in missing or (tooth == 8 and fdi not in present8):
                if tooth < 8 and fdi in missing:
                    pos += (md + 0.3) if open_space else 0.0
                continue
            a, b = pos, pos + md
            pos = b + 0.3
            cls = int(fdi_to_class(np.array([fdi]), jaw)[0])
            base = len(V)
            for u in np.linspace(a, b, nu + 1):
                x0, y0 = np.interp(u, s, xs), np.interp(u, s, ys)
                x1, y1 = np.interp(u + 0.01, s, xs), np.interp(u + 0.01, s, ys)
                tx, ty = (x1 - x0), (y1 - y0)
                tn = math.hypot(tx, ty)
                nx, ny = -ty / tn, tx / tn
                for v in np.linspace(-bl / 2, bl / 2, nv + 1):
                    z = 2.0 + h * (1 - (2 * v / bl) ** 2) * (1 - (2 * (u - a) / (b - a) - 1) ** 2 * 0.3)
                    V.append((side * (x0 + nx * v), y0 + ny * v, z))
                    vfdi.append(fdi)
            for i in range(nu):
                for j in range(nv):
                    p = base + i * (nv + 1) + j
                    q = p + nv + 1
                    tri = [(p, q, q + 1), (p, q + 1, p + 1)]
                    F += [t[::-1] if side < 0 else t for t in tri]
                    lab += [cls, cls]
    base = len(V)
    V += [(-5, -40, 0), (5, -40, 0), (0, -30, 0)]
    vfdi += [0, 0, 0]
    F.append((base, base + 1, base + 2))
    lab.append(0)
    return np.array(V, float), np.array(F, np.int64), np.array(lab, np.int64), np.array(vfdi, np.int64)


def net(lab, shift=None, conf=0.85):
    """Network-like face probabilities; ``shift`` {true class: predicted class} imitates a numbering error."""
    probs = np.full((len(lab), NUM_CLASSES), 0.002)
    out = lab.copy()
    for c in np.unique(lab):
        m = lab == c
        tgt = (shift or {}).get(int(c), int(c))
        out[m] = tgt
        probs[m, tgt] += conf
        probs[m, c] += 1 - conf if tgt != c else 0.1
    return out, probs / probs.sum(1, keepdims=True)


def cls_map(jaw, mapping):
    return {int(fdi_to_class(np.array([a]), jaw)[0]): int(fdi_to_class(np.array([b]), jaw)[0]) for a, b in mapping.items()}


def vertex_codes(F, face_lab, nV, jaw):
    out = np.zeros(nV, np.int64)
    for k in range(3):
        out[F[:, k]] = class_to_fdi(face_lab, jaw)
    return out


def fake_result(V, F, face_lab, probs, jaw, flags=()):
    """What ``Predictor.predict`` returns, for a flat-out synthetic mesh (decimated = full resolution)."""
    _, _, num = renumber_teeth(V, F, face_lab, probs, jaw)
    if num.get("applied"):
        num = dict(num, applied=False, proposed=num["changes"], changes=[])
    flags = list(flags)
    if num.get("margin") is not None and np.isfinite(num["margin"]) and num["margin"] < 2.0:
        flags.append(f"numbering uncertain (margin {num['margin']:.1f}): check")
    return {"labels": vertex_codes(F, face_lab, len(V), jaw),
            "decimated": {"vertices": V, "faces": F, "classes": face_lab, "probs": probs,
                          "classes_before_renumber": face_lab},
            "numbering": num, "report": {"flags": flags, "needs_review": bool(flags)}}


def record(name, jaw, res, gt_codes, V, F, route="net"):
    s = score_row(V, F, {"labels": gt_codes, "instances": None}, res["labels"], return_matches=True)
    m = s.pop("tir_matches")
    return n2.scan_record(name, jaw, res, route=route, subset="test", gt={"labels": gt_codes}, scores=s, matches=m)


@pytest.fixture(scope="module")
def model():
    """A v2 model fitted on synthetic ground truth: 60 arches per jaw, scale and size noise, some teeth missing."""
    rng = np.random.default_rng(1)
    recs = []
    for jaw in ("upper", "lower"):
        q1, q2 = QUAD[jaw]
        for i in range(60):
            missing = set()
            if i % 5 == 0:
                missing |= {q1 * 10 + 4, q2 * 10 + 4}           # premolar extraction
            if i % 7 == 0:
                missing |= {q1 * 10 + 7}                        # second molar not there (end of the arch)
            present8 = {q1 * 10 + 8, q2 * 10 + 8} if i % 6 == 0 else set()
            V, F, lab, _ = arch(jaw, missing, present8, scale=float(rng.uniform(0.9, 1.1)), noise=0.04, rng=rng)
            recs.append(n2.gt_record(f"S{i:03d}{jaw[0].upper()}X_{jaw}", jaw, V, F, lab))
    return n2.fit_from_gt_records(recs, source="synthetic")


# ------------------------------------------------------------------ features, records, exact rescoring
def test_tooth_features_measure_bl_and_height_like_the_jaw_check():
    from dentalseg.jawcheck import crown_features

    V, F, lab, _ = arch("upper")
    tf = tooth_features(V, F, lab, np.zeros((len(F), NUM_CLASSES)))
    cf = crown_features(V, F, lab)
    for k in range(1, 8):
        idx = [i for i, c in enumerate(tf["classes"]) if (c - 1) % 8 + 1 == k]
        assert math.isclose(float(np.mean(np.log(tf["bl"][idx]))), cf[f"bl{k}"], abs_tol=1e-9)
        assert math.isclose(float(np.mean(np.log(tf["h"][idx]))), cf[f"h{k}"], abs_tol=1e-9)


def test_scores_from_the_confusion_equal_the_benchmark_with_and_without_a_relabelling():
    jaw = "upper"
    V, F, true, gt_codes = arch(jaw, missing={14})
    lab, probs = net(true, cls_map(jaw, {15: 14, 16: 15, 17: 16}))
    gt_codes = gt_codes.copy()
    gt_codes[gt_codes == 21] = 99                               # an object: left out of the scores
    res = fake_result(V, F, lab, probs, jaw)
    rec = record("AAAAAAAA_upper", jaw, res, gt_codes, V, F)
    assert n2.check_scores(rec) == []
    for cmap in ({16: 17, 15: 16, 14: 15}, {16: 17, 15: 16, 14: 15, 13: 14}, {}):
        relab = res["labels"].copy()
        for a, b in cmap.items():
            relab[res["labels"] == a] = b
        want = score_row(V, F, {"labels": gt_codes, "instances": None}, relab)
        got = n2.scores(rec, cmap)
        for k in ("miou", "tooth_miou", "accuracy", "tooth_identification", "all_gt_identified", "all_correct",
                  "TIR", "n_pred_teeth", "missed", "extra"):
            assert got[k] == pytest.approx(want[k], abs=1e-12) if isinstance(want[k], float) else got[k] == want[k], k


def test_records_replay_the_pipelines_v1_and_review():
    jaw = "upper"
    V, F, true, gt_codes = arch(jaw, missing={14})
    lab, probs = net(true, cls_map(jaw, {15: 14, 16: 15, 17: 16}))
    rec = record("AAAAAAAA_upper", jaw, fake_result(V, F, lab, probs, jaw), gt_codes, V, F)
    assert rec["pipeline_v1"]["proposed"], "v1 should propose the fix on this arch"
    c = n2.replay_checks({"net": [rec]})["net"]
    assert c == {"n": 1, "scores_differ": [], "v1_differs": [], "review_differs": []}
    line = json.dumps(rec)
    assert "AAAAAAAA_upper" in line and len(line) < 40_000


def test_scan_record_refuses_applied_renumbering():
    V, F, true, _ = arch("upper")
    res = fake_result(V, F, *net(true), "upper")
    res["numbering"] = {"applied": True, "changes": [(1, 2)]}
    with pytest.raises(ValueError):
        n2.scan_record("AAAAAAAA_upper", "upper", res)


# ------------------------------------------------------------------ fitting
def test_fit_recovers_sizes_and_missing_frequencies(model):
    for jaw in ("upper", "lower"):
        j = model["jaws"][jaw]
        t = FittedTerms(model, jaw)
        ratio = t.md / np.array(SIZES[jaw]["md"])
        assert np.all(np.abs(ratio / np.median(ratio) - 1) < 0.08)     # md up to one measurement factor
        assert j["n_per_type"]["8"] >= 10                              # third molars fitted, not borrowed
        p = j["p_missing_inner"]
        assert p["4"] > 0.1 and p["1"] < 0.05 and p["6"] < 0.05
        pl = j["p_last"]
        assert pl["7"] > pl["6"] > pl["2"] and pl["8"] > pl["5"]
    assert model["licence_note"] and model["kind"] == "dentalseg.numbering/v2-gauss"


def test_shape_tells_premolar_from_molar_and_canine(model):
    from alignerseg.fdi import arch_index

    t = FittedTerms(model, "upper")
    V, F, lab, _ = arch("upper")
    tf = tooth_features(V, F, lab, np.zeros((len(F), NUM_CLASSES)))
    best = t.shape_loglik(tf, t.scale(tf, "upper", arch_index(tf["classes"]))).argmax(1) + 1
    types = (tf["classes"] - 1) % 8 + 1
    group = {1: "i", 2: "i", 3: "c", 4: "p", 5: "p", 6: "m", 7: "m", 8: "m"}
    assert all(group[a] == group[b] for a, b in zip(types, best))


def test_fit_from_jaw_table_runs_on_table_rows():
    rng = np.random.default_rng(2)
    rows = []
    for i in range(40):
        for jaw in ("upper", "lower"):
            s = rng.normal(0, 0.05)
            r = {"name": f"T{i:03d}AAAA_{jaw}", "jaw": jaw}
            for k in range(1, 8):
                for d in ("md", "bl", "h"):
                    r[f"{d}{k}"] = math.log(SIZES[jaw][d][k - 1]) + s + rng.normal(0, 0.03)
                r[f"miss{k}"] = 1.0 if (k == 7 and i % 5 == 0) else 0.0
            rows.append(r)
    m = n2.fit_from_jaw_table(rows)
    assert set(m["jaws"]) == {"upper", "lower"} and m["jaws"]["upper"]["p_last"] is None
    C = np.asarray(n2.type_confusion(m, rows)["lower"])
    assert np.trace(C[:, :7]) / C.sum() > 0.9


# ------------------------------------------------------------------ the modes
def test_v2_fixes_the_shift_where_a_premolar_is_missing(model):
    for jaw, shift in (("upper", {15: 14, 16: 15, 17: 16}), ("lower", {45: 44, 46: 45, 47: 46})):
        missing = {14} if jaw == "upper" else {44}
        V, F, true, gt_codes = arch(jaw, missing=missing)
        lab, probs = net(true, cls_map(jaw, shift))
        rec = record("BBBBBBBB_" + jaw, jaw, fake_result(V, F, lab, probs, jaw), gt_codes, V, F)
        assert n2.scores(rec)["all_correct"] == 0.0
        cls, info, flag = n2.final_classes(rec, "v2", model)
        cmap = n2.class_map_to_fdi(rec["regions"]["classes"], cls, jaw)
        assert n2.scores(rec, cmap)["all_correct"] == 1.0, info
        assert flag                                       # a change is always flagged for review
        same, _, flag2 = n2.final_classes(rec, "v2_flag", model)
        assert same == rec["regions"]["classes"] and flag2


def test_v2_keeps_correct_arches(model):
    for jaw in ("upper", "lower"):
        for missing in (set(), {QUAD[jaw][0] * 10 + 7}):
            V, F, true, gt_codes = arch(jaw, missing=missing)
            rec = record("CCCCCCCC_" + jaw, jaw, fake_result(V, F, *net(true), jaw), gt_codes, V, F)
            cls, info, _ = n2.final_classes(rec, "v2", model)
            assert cls == rec["regions"]["classes"], info


def test_v2_is_mirror_equivariant(model):
    jaw = "upper"
    V, F, true, _ = arch(jaw, missing={14})
    lab, probs = net(true, cls_map(jaw, {15: 14, 16: 15, 17: 16}))
    feat = tooth_features(V, F, lab, probs)
    _, new = decide_numbering_v2(feat, jaw, model)
    swap = np.r_[0, np.arange(9, 17), np.arange(1, 9)]          # class c <-> mirrored class
    Vm, Fm = V * np.array([-1.0, 1, 1]), F[:, ::-1]
    lab_m, probs_m = swap[lab], probs[:, swap]
    feat_m = tooth_features(Vm, Fm, lab_m, probs_m)
    _, new_m = decide_numbering_v2(feat_m, jaw, model)
    want = dict(zip(feat["classes"], new))
    got = dict(zip(feat_m["classes"], new_m))
    assert {int(swap[a]): int(swap[b]) for a, b in want.items()} == {int(a): int(b) for a, b in got.items()}


def test_partial_scan_ends_are_free(model):
    t = FittedTerms(model, "upper")
    cfg = NumberingConfig(missing_end=t.missing_end(NumberingConfig()), free_ends=True)
    from alignerseg.numbering import _ends

    s, e = _ends(cfg)
    assert not s.any() and not e.any()
    assert len(t.missing_end(NumberingConfig())) == 8


# ------------------------------------------------------------------ two routes, evaluation, compare
def _two_routes(model):
    jaw = "upper"
    out = {"a": [], "b": []}
    cases = [({14}, {15: 14, 16: 15, 17: 16}, None), ({14}, None, {15: 14, 16: 15, 17: 16}), (set(), None, None)]
    for i, (missing, sh_a, sh_b) in enumerate(cases):
        V, F, true, gt_codes = arch(jaw, missing=missing)
        for route, sh in (("a", sh_a), ("b", sh_b)):
            lab, probs = net(true, cls_map(jaw, sh) if sh else None)
            out[route].append(record(f"D{i:03d}AAAA_{jaw}", jaw, fake_result(V, F, lab, probs, jaw), gt_codes, V, F,
                                     route=route))
    return out


def test_two_routes_disagreement_flags_the_wrong_one(model):
    recs = _two_routes(model)
    rows = n2.evaluate(recs, model, modes=("network",))
    by = {(r["route"], r["name"]): r for r in rows}
    assert by[("a", "D000AAAA_upper")]["disagree"] == 1 and by[("b", "D001AAAA_upper")]["disagree"] == 1
    assert by[("a", "D002AAAA_upper")]["disagree"] == 0
    s = {d["route"]: d for d in n2.summarize(rows)}
    assert s["a"]["silent_routes"] == 0 and s["a"]["silent"] >= 0


def test_evaluation_writes_compare_ready_per_scan_files(tmp_path, model):
    from dentalseg.compare import compare

    recs = _two_routes(model)
    rows = n2.evaluate(recs, model)
    paths = n2.write_per_scan(rows, tmp_path)
    assert {p.name for p in paths} >= {"per_scan_a_network.csv", "per_scan_a_v2.csv", "per_scan_b_v1.csv"}
    res = compare(tmp_path / "per_scan_a_network.csv", tmp_path / "per_scan_a_v2.csv", n_boot=200)
    assert res["metrics"]["all_correct"]["candidate"] >= res["metrics"]["all_correct"]["baseline"]
    n2.write_report(tmp_path / "r.md", n2.summarize(rows), n2.replay_checks(recs), model=model)
    assert "every number correct" in (tmp_path / "r.md").read_text()


def test_tune_keeps_the_default_without_a_clear_gain(model):
    recs = _two_routes(model)
    res = n2.tune(model, recs, grid={"w_net": (0.7, 1.0), "w_shape": (1.0,), "min_gain": (2.0,)}, min_scans=5)
    assert res["chosen"] == {"w_net": 0.7, "w_shape": 1.0, "min_gain": 2.0}
    assert len(res["grid"]) == 2 and set(res["reference"]) == {"network", "v1"}


def test_failed_scans_stay_failed(model):
    recs = {"a": [n2.failed_record("EEEEEEEE_upper", "upper", "a", "test", "boom")]}
    rows = n2.evaluate(recs, model)
    assert rows and all(r["failed"] == 1 for r in rows)


# ------------------------------------------------------------------ edge rows offline
class _Case:
    def __init__(self, ec, kind, case_id, base, V, F=None, gt=None, vertex_of_base=None):
        self.ec, self.kind, self.case_id, self.base, self.V, self.F = ec, kind, case_id, base, V, F
        self.gt, self.vertex_of_base, self.info = gt, vertex_of_base, {}


def _doc(V, F, face_lab, probs, jaw, codes=()):
    res = fake_result(V, F, face_lab, probs, jaw)
    return {"jaw": jaw, "labels": res["labels"].tolist(), "_result": res, "_pose": "as_estimated",
            "quality": {"flags": [{"code": c, "severity": "review"} for c in codes]}, "scene": {"partial": False}}


def test_edge_mirror_row_offline(model):
    from dentalseg import edgesuite as es

    jaw = "upper"
    V, F, true, _ = arch(jaw, missing={14})
    swap = np.r_[0, np.arange(9, 17), np.arange(1, 9)]
    base_doc = _doc(V, F, *net(true), jaw)
    Vm, Fm = V * np.array([-1.0, 1, 1]), F[:, ::-1]
    lab_m, probs_m = net(swap[true], cls_map(jaw, {25: 24, 26: 25, 27: 26}))   # the mirrored copy comes out shifted
    case_doc = _doc(Vm, Fm, lab_m, probs_m, jaw)
    case = _Case("EC-24", "mirror", "MIRRORAA_upper", "BASEAAAA_upper", Vm, Fm)
    v = es.judge(case, case_doc, base_doc)
    recs = [n2.edge_base_record("BASEAAAA_upper", base_doc, "net"), n2.edge_record(case, case_doc, base_doc, "net", v)]
    rows = n2.evaluate_edges(recs, model)
    by = {r["mode"]: r["outcome"] for r in rows}
    assert by["network"] == v["outcome"] == "fail_silent"
    assert by["v2"] == "pass" and by["v2_flag"] == "fail_flagged"
    assert n2.edge_checks(recs, rows) == []
    summ = n2.edge_summary(rows)
    assert {s["mode"] for s in summ} == set(n2.MODES) and all(s["ec"] == "EC-24" for s in summ)


def test_edge_ground_truth_row_offline(model):
    from dentalseg import edgesuite as es

    jaw = "lower"
    V, F, true, gt_codes = arch(jaw, missing={44})
    doc = _doc(V, F, *net(true, cls_map(jaw, {45: 44, 46: 45, 47: 46})), jaw, codes=("low_tooth_confidence",))
    case = _Case("EC-01", "real", "REALAAAA_lower", "REALAAAA_lower", V, F, gt=gt_codes)
    v = es.judge(case, doc)
    rec = n2.edge_record(case, doc, None, "net", v)
    by = {r["mode"]: r["outcome"] for r in n2.evaluate_edges([rec], model)}
    assert by["network"] == v["outcome"] == "fail_silent"         # the flag it has is not a numbering flag
    assert by["v2"] == "pass"


# ------------------------------------------------------------------ plumbing
def test_official_metrics_return_their_matches():
    from alignerseg.metrics import official_3dteethseg

    V = np.array([[0, 0, 0], [1, 0, 1], [0, 1, 0.5], [10, 0, 0], [11, 0, 1], [10, 1, 0.5]], float)
    g = np.array([11, 11, 11, 12, 12, 12])
    p = np.array([11, 11, 11, 13, 13, 13])
    gi = np.array([1, 1, 1, 2, 2, 2])
    out = official_3dteethseg(V, g, gi, p, gi, return_matches=True)
    assert out["matches"] == [(11, 11, True), (12, 13, True)] and out["TIR"] == 0.5
    assert "matches" not in official_3dteethseg(V, g, gi, p, gi)


def test_jsonl_outputs_are_scanned_strictly(tmp_path):
    from dentalseg.privacy import privacy_scan

    p = tmp_path / "records.jsonl"
    p.write_text('{"name":"AAAAAAAA_upper","x":0.2026111509}\n{"note":"run 2026-11-15"}\n')
    found = privacy_scan([p])
    assert len(found) == 1 and found[0]["severity"] == "error" and found[0]["where"].endswith(":2")


def test_cli_fit_and_eval(tmp_path, model):
    from dentalseg.cli import main

    recs = _two_routes(model)
    for route, rs in recs.items():
        n2.write_records(rs, tmp_path / f"{route}.jsonl")
    n2.save_model(model, tmp_path / "m.json")
    rc = main(["numbering-eval", "--records", f"a={tmp_path / 'a.jsonl'}", f"b={tmp_path / 'b.jsonl'}",
               "--model", str(tmp_path / "m.json"), "--out", str(tmp_path / "ev")])
    assert rc == 0
    s = json.loads((tmp_path / "ev" / "summary.json").read_text())
    assert {d["mode"] for d in s["summary"]} == set(n2.MODES) and s["review_curve"]
    rc = main(["numbering-tune", "--model", str(tmp_path / "m.json"), "--val", f"a={tmp_path / 'a.jsonl'}",
               "--out", str(tmp_path / "t.json")])
    assert rc == 0 and json.loads((tmp_path / "t.json").read_text())["config"]
    rc = main(["numbering-eval", "--records", f"a={tmp_path / 'a.jsonl'}", f"b={tmp_path / 'b.jsonl'}",
               "--model", f"a={tmp_path / 't.json'}", f"b={tmp_path / 'm.json'}", "--out", str(tmp_path / "ev2")])
    s2 = json.loads((tmp_path / "ev2" / "summary.json").read_text())
    assert rc == 0 and set(s2["model_config"]) == {"a", "b"}
    rc = main(["numbering-eval", "--records", f"a={tmp_path / 'a.jsonl'}", "--out", str(tmp_path / "ev3")])
    s3 = json.loads((tmp_path / "ev3" / "summary.json").read_text())
    assert rc == 0 and {d["mode"] for d in s3["summary"]} == {"network", "v1"} and s3["model_config"] is None


def test_merging_relabelling_is_exact_for_the_vertex_scores():
    jaw = "upper"
    V, F, true, gt_codes = arch(jaw, missing={14})
    lab, probs = net(true, cls_map(jaw, {15: 14, 16: 15, 17: 16}))
    res = fake_result(V, F, lab, probs, jaw)
    rec = record("AAAAAAAA_upper", jaw, res, gt_codes, V, F)
    cmap = {14: 15}                                   # 14 and 15 merge: the vertex scores stay exact (TIR does not)
    relab = res["labels"].copy()
    relab[res["labels"] == 14] = 15
    want = score_row(V, F, {"labels": gt_codes, "instances": None}, relab)
    got = n2.scores(rec, cmap)
    for k in ("miou", "tooth_miou", "accuracy", "tooth_identification", "all_correct", "n_pred_teeth", "missed", "extra"):
        assert got[k] == pytest.approx(want[k], abs=1e-12) if isinstance(want[k], float) else got[k] == want[k], k


class _FullPredictor:
    """Returns what ``Predictor.predict`` returns, from the ground truth with one scan shifted (no network)."""

    def __init__(self, gt_cls):
        self.gt_cls = gt_cls

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False, x_shift_mm=0.0):
        vcls = self.gt_cls[name]
        face = vcls[F[:, 0]]
        shift = cls_map(jaw, {35: 34, 36: 35, 37: 36}) if name.startswith("SHIFT") else None
        lab, probs = net(face, shift)
        res = fake_result(np.asarray(V, float), np.asarray(F), lab, probs, jaw)
        res["report"].update(teeth=[], auto_fixes=[], orientation={"front_checks_agree": True})
        res["frame"] = None
        return res


def test_bench_exports_records_that_reproduce_its_scores(tmp_path):
    from alignerseg.io import save_ply, write_labels_json
    from alignerseg.synth import generate_jaw
    from dentalseg import bench as bm

    rng = np.random.default_rng(3)
    gt_cls, names = {}, ["GOODAAAA_lower", "SHIFTAAA_lower", "CRASHAAA_lower"]
    for n in names[:2]:
        V, F, cls, _ = generate_jaw("lower", rng, spacing=0.9)
        gt_cls[n] = cls
        save_ply(tmp_path / "raw" / n / f"{n}.ply", V, F)
        write_labels_json(tmp_path / "raw" / n / f"{n}.json", class_to_fdi(cls, "lower"), "lower", n.split("_")[0])
    src = bm.scan_sources([tmp_path / "raw"], [])
    w = n2.RecordWriter(tmp_path / "rec.jsonl")
    rows = bm.bench(_FullPredictor(gt_cls), names, src, tmp_path / "b", log=lambda *a: None, export=w, route="r")
    w.close()
    recs = n2.read_records(tmp_path / "rec.jsonl")
    assert [r["name"] for r in recs] == names and recs[2]["failed"] == 1
    assert all("tir_matches" not in r for r in rows)                      # matches never become a column
    pcs = recs[0]["partial_cues"]                                         # D-69: the cues travel with the record
    assert pcs["n_teeth"] > 0 and pcs["cut_max"] == 0.0 and "u_shape" in pcs and "side_geom" not in pcs
    c = n2.replay_checks({"r": recs})["r"]
    assert c["n"] == 2 and not c["scores_differ"] and not c["review_differs"] and not c["v1_differs"], c
    ev = {(r["name"], r["mode"]): r for r in n2.evaluate({"r": recs}, None, modes=("network", "v1"))}
    by = {r["name"]: r for r in rows}
    assert ev[("SHIFTAAA_lower", "network")]["all_correct"] == by["SHIFTAAA_lower"]["all_correct"]
    assert ev[("CRASHAAA_lower", "network")]["failed"] == 1


def test_edge_suite_exports_records_without_changing_verdicts(tmp_path):
    from alignerseg.synth import generate_jaw
    from dentalseg import edgesuite as es

    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(7), missing_prob=0.0, third_molar_prob=0.0)
    base = es.Scan("SYNTHB01_lower", "lower", V, F, class_to_fdi(cls, "lower"))
    cases = es.gen_mirror(base) + es.gen_jaw_swap(base)

    class Oracle:
        def predict(self, V2, F2, jaw, name="scan", flip_occlusal=False, flip_anterior=False, x_shift_mm=0.0):
            from scipy.spatial import cKDTree

            from alignerseg.canonical import estimate_frame

            frame = estimate_frame(V2, F2)
            lab = class_to_fdi(cls[cKDTree(V).query(V2)[1]], jaw)
            return {"labels": lab, "frame": frame,
                    "report": {"teeth": [], "flags": [], "auto_fixes": [], "orientation": dict(frame.quality)}}

    plain = es.run_cases(cases, Oracle(), tmp_path / "a", base_scans={base.name: base}, log=lambda *_: None)
    w = n2.RecordWriter(tmp_path / "edge.jsonl")
    rows = es.run_cases(cases, Oracle(), tmp_path / "b", base_scans={base.name: base}, log=lambda *_: None,
                        export=w, route="oracle")
    w.close()
    assert [r["outcome"] for r in rows] == [r["outcome"] for r in plain]
    recs = n2.read_records(tmp_path / "edge.jsonl")
    assert [r["subset"] for r in recs] == ["edge_base", "edge", "edge"]
    assert "pair" in recs[1] and recs[1]["case_kind"] == "mirror" and "pair" not in recs[2]
    assert recs[1]["partial_cues"]["n_teeth"] > 0 and "side_geom" in recs[1]["partial_cues"]
    out = n2.evaluate_edges(recs, None, modes=("network",))
    assert n2.edge_checks(recs, out) == []


def test_the_model_alone_numbers_held_out_ground_truth(model):
    rng = np.random.default_rng(9)
    recs = []
    for i, jaw in enumerate(("upper", "lower") * 4):
        q1 = QUAD[jaw][0]
        V, F, lab, _ = arch(jaw, missing={q1 * 10 + 4} if i % 2 else set(), scale=float(rng.uniform(0.95, 1.05)),
                            noise=0.02, rng=rng)
        recs.append(n2.gt_record(f"H{i:03d}AAAA_{jaw}", jaw, V, F, lab, subset="test"))
    out = n2.prior_check(recs, model)
    assert set(out) == {"upper", "lower"}
    for d in out.values():
        assert d["n"] == 4 and d["skipped"] == 0 and d["exact"] >= 3 and d["teeth_right"] >= 0.9 * d["teeth"]


def test_edge_checks_keep_rows_apart_when_a_scan_is_in_several(model):
    """A real scan can be a case of EC-01 and EC-07 at once, with different verdicts (run 2-4: 9 false 'differ')."""
    from dentalseg import edgesuite as es

    jaw = "lower"
    V, F, true, gt_codes = arch(jaw, missing={44})
    doc = _doc(V, F, *net(true, cls_map(jaw, {45: 44, 46: 45, 47: 46})), jaw, codes=("low_tooth_confidence",))
    recs = []
    for ec in ("EC-01", "EC-07"):
        case = _Case(ec, "real", "REALAAAA_lower", "REALAAAA_lower", V, F, gt=gt_codes)
        recs.append(n2.edge_record(case, doc, None, "net", es.judge(case, doc)))
    assert [r["outcome_pipeline"] for r in recs] == ["fail_silent", "fail_flagged"]
    rows = n2.evaluate_edges(recs, model, modes=("network",))
    assert n2.edge_checks(recs, rows) == []


def _fragment_record():
    """Ground truth 0 / 11 / 12 / 13; the network adds a 4-vertex '18' on the gingiva (counts at full resolution)."""
    gt, pred = [0, 11, 12, 13], [0, 11, 12, 13, 18]
    n = np.zeros((4, 5))
    n[0, 0], n[0, 4], n[1, 1], n[2, 2], n[3, 3] = 500, 4, 100, 90, 110
    return {"confusion": {"gt": gt, "pred": pred, "n": n.ravel().tolist()}}, gt, pred, n


def test_small_teeth_map_is_the_pipelines_rule_on_the_records():
    from alignerseg.postprocess import drop_small_teeth

    rec, gt, pred, n = _fragment_record()
    assert n2.scores(rec)["all_correct"] == 0.0 and n2.scores(rec)["extra"] == "18"
    m = n2.small_teeth_map(rec, 0.1)
    assert m == {18: 0} and n2.scores(rec, m)["all_correct"] == 1.0
    assert n2.small_teeth_map(rec, 0.0) == {} and n2.small_teeth_map(rec, 0.1, min_teeth=5) == {}
    assert n2.small_teeth_map(rec, 0.1, {13: 14}) == {13: 14, 18: 0}   # after a mode's renumbering
    labels = np.repeat(pred, n.sum(0).astype(int))                     # the same counts as vertex labels
    out, notes = drop_small_teeth(labels, 0.1)
    assert [x["class"] for x in notes] == [c for c, v in m.items() if v == 0]
    assert notes[0]["n_vertices"] == 4 and notes[0]["median"] == 95.0 and not (out == 18).any()


def test_drop_small_teeth_needs_three_teeth_and_a_positive_fraction():
    from alignerseg.postprocess import drop_small_teeth

    two = np.array([0] * 10 + [1] * 100 + [2] * 3)
    assert drop_small_teeth(two, 0.1)[1] == [] and (drop_small_teeth(two, 0.1)[0] == two).all()
    four = np.array([0] * 10 + [1] * 100 + [2] * 100 + [3] * 100 + [4] * 30)
    assert drop_small_teeth(four, 0.0)[1] == [] and drop_small_teeth(four, 0.1)[1] == []
    assert [x["class"] for x in drop_small_teeth(four, 0.5)[1]] == [4]


def test_evaluation_mode_with_the_small_tooth_rule(model):
    jaw = "upper"
    V, F, true, gt_codes = arch(jaw)
    lab, probs = net(true)
    c18 = int(fdi_to_class(np.array([18]), jaw)[0])
    far = V.max(0) + 5.0                                        # a lone triangle off the arch: the fragment
    V2 = np.vstack([V, far, far + [0.4, 0, 0], far + [0, 0.4, 0]])
    F2 = np.vstack([F, [[len(V), len(V) + 1, len(V) + 2]]])
    lab2, probs2 = np.append(lab, c18), np.vstack([probs, np.eye(NUM_CLASSES)[c18]])
    gt2 = np.append(gt_codes, [0, 0, 0])
    rec = record("AAAAAAAA_upper", jaw, fake_result(V2, F2, lab2, probs2, jaw), gt2, V2, F2)
    with pytest.raises(ValueError):
        n2.evaluate({"net": [rec]}, None, modes=("network+frag",))
    rows = {r["mode"]: r for r in n2.evaluate({"net": [rec]}, None, modes=("network", "network+frag"),
                                              fragments=0.2)}           # 3 vertices against 30 per tooth
    assert rows["network"]["all_correct"] == 0.0 and rows["network"]["extra"] == "18"
    assert rows["network+frag"]["all_correct"] == 1.0 and rows["network+frag"]["fragments"] == "18"
    assert rows["network+frag"]["renumbered"] == 0 and rows["network"]["fragments"] == ""
    s = {d["mode"]: d for d in n2.summarize(list(rows.values()))}
    assert s["network+frag"]["fragment_scans"] == 1 and s["network"]["fragment_scans"] == 0


def test_the_merge_variant_joins_a_fragment_to_the_tooth_it_touches():
    from alignerseg.postprocess import drop_small_teeth

    # a strip of vertices 0..9: gingiva 0-1, tooth 1 at 2-4, a 1-vertex fragment of 5 at 5, tooth 2 at 6-8, gingiva 9
    lab = np.array([0, 0, 1, 1, 1, 5, 2, 2, 2, 0] + [1] * 20 + [2] * 20 + [3] * 23)
    edges = np.array([[i, i + 1] for i in range(9)])
    out, notes = drop_small_teeth(lab, 0.1)
    assert notes[0]["class"] == 5 and notes[0]["into"] == 0 and out[5] == 0
    out, notes = drop_small_teeth(lab, 0.1, edges=edges)                 # touches 1 and 2 once each: the first
    assert notes[0]["into"] in (1, 2) and out[5] == notes[0]["into"] and (out[:5] == lab[:5]).all()
    lone = lab.copy()
    lone[5], edges2 = 5, np.array([[4, 5]])
    lone[4] = 0                                                           # only gingiva around it: gingiva
    out, notes = drop_small_teeth(lone, 0.1, edges=edges2)
    assert notes[0]["into"] == 0 and out[5] == 0
