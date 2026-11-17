"""Gate logic: a synthetic run that passes every MVP gate end to end (CLI, manifest, report),
and synthetic data that fails each rule type (point estimate, Clopper-Pearson upper bound,
ICC lower CI bound, subgroup rule, coverage), plus tuning and frozen-test safeguards."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

try:
    import photoanalysis  # noqa: F401
except ModuleNotFoundError:  # source checkout without installation
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from photoanalysis.evaluation import cli
from photoanalysis.evaluation import gates as G
from photoanalysis.evaluation import io as E
from photoanalysis.evaluation import manifest as MF

ROOT = Path(__file__).resolve().parents[2]
GATES = ROOT / "evaluation" / "gates.yaml"
VIEWS = list(E.VIEW_CLASSES)
QC_CODES = ["BLUR", "SPECULAR_GLARE", "FRAMING_POSTERIOR", "FRAMING_FACE"]
ORDINAL = {"smile.lip_line": ["low", "average", "high"]}
HEAD_POSE_KEYS = ["rest.incisor_display", "smile.gingival_display", "smile.midline.upper_to_facial_offset",
                  "smile.midline.lower_to_facial_offset", "occlusion.midline.lower_to_upper_offset"]
CONTINUOUS = {  # key: (unit, mean, between-patient SD, model noise SD)
    "rest.incisor_display": ("mm", 2.0, 2.0, 0.15),
    "smile.incisor_display_ratio": ("ratio", 0.8, 0.15, 0.02),
    "smile.gingival_display": ("mm", 1.0, 2.0, 0.15),
    "smile.midline.upper_to_facial_offset": ("mm", 0.0, 1.5, 0.15),
    "smile.midline.lower_to_facial_offset": ("mm", 0.0, 1.5, 0.15),
    "occlusion.midline.lower_to_upper_offset": ("mm", 0.0, 1.5, 0.15),
    "smile.occlusal_cant.interpupillary": ("deg", 0.0, 2.0, 0.3),
    "smile.commissure_cant": ("deg", 0.0, 2.0, 0.3),
}


# --------------------------------------------------------------------------------------
# synthetic data that passes every MVP gate
# --------------------------------------------------------------------------------------

def synthetic_records(seed: int = 0, n_test: int = 32, n_val: int = 22, n_cls_extra: int = 250) -> dict[str, list[dict]]:
    """`n_cls_extra` patients carry only view, rotation and parity rows: the costly-error rule counts cases
    (audit P1-01), and without an error it needs 60 (view), 122 (parity, with and without STL each) and 245
    (rotation) cases in the MVP."""
    rng = np.random.default_rng(seed)
    test = [f"P{i:02d}" for i in range(1, n_test + 1)]
    val = [f"V{i:02d}" for i in range(1, n_val + 1)]
    rec: dict[str, list[dict]] = {k: [] for k in ("classification", "landmarks", "continuous", "categorical",
                                                  "segmentation", "detection", "scale", "decisions",
                                                  "probabilities", "latency")}
    flip = {"direct": "mirrored", "mirrored": "direct"}
    for pi, p in enumerate(test):
        cam = "dslr" if pi % 2 == 0 else "phone"
        for vi, view in enumerate(VIEWS):
            base = dict(patient_id=p, image_id=f"v_{view}", split="test", camera=cam)
            cls = rec["classification"]
            cls.append(dict(base, task="view", y_true=view, y_pred=view, p_pred=0.99))
            rot = ["0", "90", "180", "270"][(pi + vi) % 4]
            cls.append(dict(base, task="rotation", y_true=rot, y_pred=rot))
            side = ["right", "left", "none"][(pi + vi) % 3]
            cls.append(dict(base, task="visible_side", y_true=side, y_pred=side))
            unusable = vi in (12, 13)
            false_alarm = (not unusable) and vi == 5 and pi % 4 == 0
            cls.append(dict(base, task="qc_unusable", y_true=int(unusable), y_pred=int(unusable or false_alarm)))
            for qi, code in enumerate(QC_CODES):
                pos = vi in ((qi + 1) % 14, (qi + 5) % 14, (qi + 9) % 14)
                pred = pos
                if pi == qi and vi == (qi + 1) % 14:
                    pred = False
                if pi == qi + 10 and vi == (qi + 2) % 14:
                    pred = True
                cls.append(dict(base, task=f"qc_issue:{code}", y_true=int(pos), y_pred=int(pred)))
        for k in range(5):  # parity: originals and synthetic mirrors
            truth = "direct" if (pi + k) % 3 else "mirrored"
            for m, lab in ((0, truth), (1, flip[truth])):
                rec["classification"].append(dict(patient_id=p, image_id=f"v_{VIEWS[k]}", task="parity", y_true=lab,
                                                  y_pred=lab, split="test", mirrored=m, has_stl=int(pi % 2 == 0),
                                                  camera=cam))
        # landmarks: face points on the rest photo, dental and contact points on the smile photo
        double = pi < 13
        lm = dict(patient_id=p, crop_scale=0.25, norm_px=600.0, mm_per_px=0.1, split="test", camera=cam)
        points = [("v_eo_frontal_rest", n, 2.5) for n in ("pu_r", "pu_l", "ch_r", "ch_l", "sn", "sto", "en_r", "en_l")]
        points += [("v_eo_frontal_rest", n, 8.0) for n in ("g", "pog_s", "me_s")]
        points += [("v_eo_frontal_smile", n, 1.5) for n in ("ie_11", "ie_21", "ie_12", "ie_22", "um_inc", "lm_inc")]
        points += [("v_eo_frontal_smile", n, 2.5) for n in ("gz_11", "gz_21")]
        for img, name, sd in points:
            xt, yt = rng.uniform(500, 1500, 2)
            row = dict(lm, image_id=img, name=name, x_true=xt, y_true=yt, x_pred=xt + rng.normal(0, sd),
                       y_pred=yt + rng.normal(0, sd), rater_true="doctor_a")
            rec["landmarks"].append(row)
            if double:
                rec["landmarks"].append(dict(row, x_true=xt + rng.normal(0, 5.0), y_true=yt + rng.normal(0, 5.0),
                                             rater_true="doctor_b"))
        x0, y0 = 1000.0, 900.0
        for name, (x, y) in {"cp_12_11": (x0 - 85, y0), "cp_11_21": (x0, y0 + 2), "cp_21_22": (x0 + 85, y0)}.items():
            rec["landmarks"].append(dict(lm, image_id="v_eo_frontal_smile", name=name, x_true=x, y_true=y,
                                         x_pred=x + rng.normal(0, 0.3), y_pred=y + rng.normal(0, 0.3),
                                         rater_true="doctor_a"))
        # continuous parameters: model vs doctor_a, doctor_b on 12 patients
        for key, (unit, mu, sd, noise) in CONTINUOUS.items():
            truth = rng.normal(mu, sd)
            img = "v_eo_frontal_rest" if key.startswith("rest.") else "v_eo_frontal_smile"
            base = dict(patient_id=p, case_id="c1", image_id=img, key=key, unit=unit, split="test", camera=cam)
            rec["continuous"] += [dict(base, rater="doctor_a", value=truth),
                                  dict(base, rater="model", value=truth + rng.normal(0, noise))]
            if pi < 12:
                rec["continuous"].append(dict(base, rater="doctor_b", value=truth + rng.normal(0, 2 * noise)))
        # categorical parameters
        for key, levels in (("smile.lip_line", ORDINAL["smile.lip_line"]),
                            ("smile.incisal_lower_lip_contact", ["touching", "not_touching", "covered"])):
            truth = levels[(pi * 7 + len(key)) % 3]
            model = levels[(levels.index(truth) + 1) % 3] if pi in (3, 17) else truth
            base = dict(patient_id=p, case_id="c1", key=key, split="test", camera=cam)
            rec["categorical"] += [dict(base, rater="doctor_a", value=truth), dict(base, rater="model", value=model)]
            if pi < 12:
                other = levels[(levels.index(truth) + 1) % 3] if pi in (1, 6) else truth
                rec["categorical"].append(dict(base, rater="doctor_b", value=other))
        # masks and object detection
        for cls_name, (tp, err) in {"teeth_region": (9500, 500), "lip_upper": (9000, 450), "lip_lower": (9000, 450),
                                    "gingiva": (4000, 700)}.items():
            rec["segmentation"].append(dict(patient_id=p, image_id="v_eo_frontal_smile", view_type="eo_frontal_smile",
                                            cls=cls_name, tp=tp, fp=int(err + rng.integers(-50, 50)),
                                            fn=int(err + rng.integers(-50, 50)), split="test", camera=cam))
        for ii, img in enumerate(("v_eo_frontal_smile", "v_io_frontal_occlusion")):
            for ci, obj in enumerate(("tongue", "finger", "retractor", "mirror_edge")):
                present = (pi + ci + ii) % 3 == 0
                pred = (not present) if (pi == ci and ii == 0) else present
                rec["detection"].append(dict(patient_id=p, image_id=img, cls=obj, present_true=int(present),
                                             present_pred=int(pred), split="test", camera=cam))
        # calibration
        rec["scale"].append(dict(patient_id=p, image_id="v_eo_frontal_smile", kind="stl_tooth_scale", scale_ref=0.1,
                                 scale_pred=0.1 * (1 + rng.normal(0, 0.01)), rel_sigma=0.012, split="test", camera=cam))
        rec["scale"].append(dict(patient_id=p, image_id="v_eo_frontal_rest", kind="scale_transfer", scale_ref=0.1,
                                 scale_pred=0.1 * (1 + rng.normal(0, 0.015)), split="test", camera=cam))
        # perfectly calibrated probabilities
        for task in ("view", "parity"):
            for prob, n, k in ((0.95, 20, 19), (0.8, 10, 8), (0.6, 5, 3)):
                rec["probabilities"] += [dict(patient_id=p, task=task, p_pred=prob, correct=int(j < k), split="test",
                                              camera=cam) for j in range(n)]
    for qi in range(n_cls_extra):   # cases for the costly-error rules only
        q = f"Q{qi:03d}"
        cam = "dslr" if qi % 2 == 0 else "phone"
        for k, view in enumerate(("eo_frontal_smile", "eo_frontal_rest", "io_frontal_occlusion")):
            base = dict(patient_id=q, image_id=f"v_{view}", split="test", camera=cam)
            rec["classification"].append(dict(base, task="view", y_true=view, y_pred=view, p_pred=0.99))
            rot = ["0", "90", "180", "270"][(qi + k) % 4]
            rec["classification"].append(dict(base, task="rotation", y_true=rot, y_pred=rot))
            truth = "direct" if (qi + k) % 3 else "mirrored"
            for m, lab in ((0, truth), (1, flip[truth])):
                rec["classification"].append(dict(base, task="parity", y_true=lab, y_pred=lab, mirrored=m,
                                                  has_stl=int(qi % 2 == 0)))
    # posed subset: 10 persons x yaw, pitch in {0, +-3, +-6}
    for si in range(10):
        s = f"S{si + 1:02d}"
        frontal = {k: rng.normal(1.0, 1.0) for k in HEAD_POSE_KEYS}
        for yaw in (-6, -3, 0, 3, 6):
            for pitch in (-6, -3, 0, 3, 6):
                for key in HEAD_POSE_KEYS:
                    dev = 0.0 if yaw == 0 and pitch == 0 else rng.uniform(-0.3, 0.3)
                    v = frontal[key] + dev
                    rec["continuous"].append(dict(patient_id=s, case_id="pose", image_id=f"pose_y{yaw}_p{pitch}",
                                                  key=key, unit="mm", rater="model", value=v, ci_lo=v - 0.5,
                                                  ci_hi=v + 0.5, pose_person=s, yaw_deg=yaw, pitch_deg=pitch,
                                                  split="test"))
    # abstention decisions: wrong answers share one low confidence, so tuning cannot dip into them
    for p in val + test:
        for key in ("rest.incisor_display", "smile.midline.upper_to_facial_offset", "smile.lip_line"):
            for j in range(10):
                wrong = j == 0
                rec["decisions"].append(dict(patient_id=p, key=key, correct=int(not wrong),
                                             confidence=0.1 if wrong else round(float(rng.uniform(0.3, 1.0)), 6),
                                             split="val" if p in val else "test"))
    for scenario, lo, hi, n in (("qc_image", 0.5, 1.5, 50), ("case_full", 15, 25, 20), ("load_qc", 1, 2, 50),
                                ("load_case", 30, 45, 20)):
        rec["latency"] += [dict(scenario=scenario, seconds=float(v)) for v in rng.uniform(lo, hi, n)]
    return rec


def _write_csv(path: Path, rows: list[dict]) -> None:
    header: list[str] = []
    for r in rows:
        header += [k for k in r if k not in header]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=header, restval="")
        w.writeheader()
        w.writerows(rows)


def write_dataset(root: Path, rec: dict[str, list[dict]], *, n_boot: int = 40) -> Path:
    """CSV tables, dummy test images, the frozen manifest and a run config under ``root``."""
    data = root / "tables"
    data.mkdir(parents=True)
    for name, rows in rec.items():
        _write_csv(data / f"{name}.csv", rows)
    images = root / "images"
    test_images = {(r["patient_id"], r["image_id"]) for rows in rec.values() for r in rows
                   if r.get("split") == "test" and r.get("image_id")}
    for pid, iid in sorted(test_images):
        (images / pid).mkdir(parents=True, exist_ok=True)
        (images / pid / f"{iid}.jpg").write_bytes(f"{pid}/{iid}\n".encode())
    MF.write_manifest(MF.build_manifest(MF.scan_entries(images), images, description="synthetic"),
                      root / "manifest.json")
    cfg = {
        "run_id": "synthetic-mvp",
        "stage": "mvp",
        "split": "test",
        "gates": str(GATES),
        "tables": {name: f"tables/{name}.csv" for name in rec},
        "subgroup_columns": ["camera"],
        "ordinal_levels": ORDINAL,
        "inter_expert": "compute",
        "n_boot": n_boot,
        "seed": 1,
        "frozen_test": {"manifest": "manifest.json", "data_root": "images"},
        "output_dir": "report",
    }
    path = root / "run.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic")
    return write_dataset(root, synthetic_records())


def test_synthetic_mvp_run_passes_every_gate(dataset):
    out = dataset.parent / "report"
    assert cli.main(["run", "--config", str(dataset), "--out", str(out)]) == 0
    doc = json.loads((out / "report.json").read_text(encoding="utf-8"))
    bad = [(r["name"], r["status"], r["notes"]) for r in doc["results"] if r["status"] not in ("pass", "info")]
    assert bad == []
    assert doc["summary"]["verdict"] == "PASS"
    names = {r["name"] for r in doc["results"]}
    for expected in ("view.accuracy", "rotation.accuracy", "parity.with_stl.error_rate", "qc.issue.f1[qc_issue:BLUR]",
                     "masks.dice[lip_lower]", "masks.detection_f1[mirror_edge]",
                     "contact_points.width_rel_error.p95", "face_landmarks.mre_px", "dental_points.sdr_1mm",
                     "continuous.exposures.icc[smile.incisor_display_ratio]", "continuous.cant.loa[smile.commissure_cant]",
                     "head_pose.ci95_coverage", "categorical.kappa[smile.lip_line]", "calibration.scale_transfer.p95",
                     "undetermined.precision[smile.lip_line]", "probability_calibration.ece[parity]",
                     "load.case_full.p95", "protocol.frozen_manifest", "protocol.inter_expert_subset[landmarks]"):
        assert expected in names
    by_name = {r["name"]: r for r in doc["results"]}
    # the ratio key's LoA is reported, not judged against a mm limit
    assert by_name["continuous.exposures.loa[smile.incisor_display_ratio]"]["status"] == "info"
    # relative thresholds resolved from the rater columns
    assert "x inter-expert" in by_name["face_landmarks.mre_px"]["threshold_text"]
    assert any(c["ceiling"] == "categorical_kappa" for c in doc["meta"]["ceilings"])
    assert doc["meta"]["manifest"]["verified"] is True and doc["meta"]["n_boot"] == 40
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "**Verdict: PASS**" in md and "Confusion matrix" in md and "## Subgroups" in md
    assert "Mutual confusion eo_frontal_rest / eo_frontal_lips_apart" in md


def test_test_split_requires_a_verified_manifest(dataset, tmp_path):
    root = dataset.parent
    victim = next((root / "images" / "P01").iterdir())
    original = victim.read_bytes()
    try:
        victim.write_bytes(b"tampered")
        out = tmp_path / "rep"
        assert cli.main(["run", "--config", str(dataset), "--out", str(out)]) == 2  # refused, nothing evaluated
        assert not (out / "report.json").exists()
        assert cli.main(["run", "--config", str(dataset), "--out", str(out), "--allow-unverified-test",
                         "--n-boot", "5"]) == 1
        doc = json.loads((out / "report.json").read_text(encoding="utf-8"))
        assert doc["meta"]["allow_unverified_test"] is True and doc["summary"]["verdict"] == "FAIL"
        manifest_result = next(r for r in doc["results"] if r["name"] == "protocol.frozen_manifest")
        assert manifest_result["status"] == "fail"
        assert any("changed" in p for p in manifest_result["details"]["problems"])
        assert "DEVELOPMENT OVERRIDE" in (out / "report.md").read_text(encoding="utf-8")
    finally:
        victim.write_bytes(original)
    # the flag on an intact set changes nothing, but it is still recorded
    out2 = tmp_path / "rep2"
    assert cli.main(["run", "--config", str(dataset), "--out", str(out2), "--allow-unverified-test", "--n-boot", "5"]) == 0
    doc = json.loads((out2 / "report.json").read_text(encoding="utf-8"))
    manifest_result = next(r for r in doc["results"] if r["name"] == "protocol.frozen_manifest")
    assert manifest_result["status"] == "pass" and "had no effect" in manifest_result["notes"][0]
    assert doc["meta"]["allow_unverified_test"] is True


# --------------------------------------------------------------------------------------
# targeted failures
# --------------------------------------------------------------------------------------

def _gates(*ids: str, stage: str = "mvp") -> list[G.GateDef]:
    found = [g for g in G.load_gates(GATES, stage) if g.id in ids]
    assert {g.id for g in found} == set(ids)
    return found


def _run(tables: dict, *ids: str, stage: str = "mvp", **cfg) -> dict[str, G.GateResult]:
    config = {"stage": stage, "split": "test", "n_boot": 30, "seed": 0, "subgroup_columns": ["camera"], **cfg}
    return {r.name: r for r in G.evaluate_all(tables, config, _gates(*ids, stage=stage))}


def _check(result: G.GateResult, rule: str) -> G.Check:
    return next(c for c in result.checks if c.rule == rule)


def _cls(rows: list[dict]) -> dict:
    return {"classification": E.table_from_records("classification", rows, subgroup_columns=["camera"])}


def test_point_estimate_failure():
    rows = []
    for p in range(30):
        for vi, view in enumerate(VIEWS):
            wrong = (p * 14 + vi) % 21 == 0  # 20 of 420 wrong -> 95.2 %
            rows.append(dict(patient_id=f"P{p}", image_id=f"i{vi}", task="view", y_true=view, split="test",
                             y_pred=VIEWS[(vi + 1) % 14] if wrong else view))
    r = _run(_cls(rows), "view.accuracy")["view.accuracy"]
    assert r.status == "fail" and r.passed is False
    assert _check(r, "point").passed is False
    assert r.value == pytest.approx(400 / 420)
    assert r.ci is not None and r.ci[0] < r.value < r.ci[1]
    assert r.details["confusion_matrix"]["pred_labels"][-1] == "undetermined"


def test_clopper_pearson_upper_bound_failure():
    rows = [dict(patient_id=f"P{p}", image_id=f"i{j}", task="rotation", y_true="90",
                 y_pred="0" if (p, j) == (0, 0) else "90", split="test") for p in range(20) for j in range(10)]
    r = _run(_cls(rows), "rotation.accuracy")["rotation.accuracy"]
    assert r.value == pytest.approx(0.995)
    assert _check(r, "point").passed is True           # 199/200 meets 99.5 %
    cp = _check(r, "cp_upper")                         # but 1/200 has a CP upper bound of ~2.7 % > 1.5 %
    assert cp.passed is False and cp.threshold == pytest.approx(3 * 0.005) and cp.value > 0.02
    assert r.status == "fail"
    # v1 tightens the factor to 1.5
    r1 = _run(_cls(rows), "rotation.accuracy", stage="v1")["rotation.accuracy"]
    assert _check(r1, "cp_upper").threshold == pytest.approx(1.5 * 0.005)


def test_icc_lower_bound_failure():
    ref = [1.0, 2.0, 3.0, 4.0, 5.0]
    model = [1.5, 1.5, 3.5, 3.5, 5.5]
    rows = []
    for i, (a, m) in enumerate(zip(ref, model)):
        base = dict(patient_id=f"P{i}", case_id="c1", key="rest.incisor_display", unit="mm", split="test")
        rows += [dict(base, rater="doctor_a", value=a), dict(base, rater="model", value=m)]
    tables = {"continuous": E.table_from_records("continuous", rows)}
    r = _run(tables, "continuous.exposures.icc")["continuous.exposures.icc[rest.incisor_display]"]
    assert r.value == pytest.approx(0.952, abs=1e-3)
    assert _check(r, "point").passed is True             # ICC 0.95 >= 0.90
    low = _check(r, "icc_ci_lower")                      # F-based lower bound 0.64 < 0.75
    assert low.passed is False and low.value == pytest.approx(0.637, abs=1e-3)
    assert r.status == "fail" and r.ci_method.startswith("F-based")
    # the other exposure keys are absent: reported as not evaluated, never silently skipped
    other = _run(tables, "continuous.exposures.icc")["continuous.exposures.icc[smile.gingival_display]"]
    assert other.status == "not_evaluated"


def test_continuous_gates_judge_one_unit_per_key():
    rng = np.random.default_rng(2)
    rows = []
    for p in range(30):
        unit = "mm" if p < 24 else "ratio"  # 6 uncalibrated cases report a ratio
        truth = rng.normal(2.0, 1.5) if unit == "mm" else rng.normal(0.2, 0.15)
        noise = 0.1 if unit == "mm" else 0.01
        for key in ("rest.incisor_display", "smile.gingival_display"):
            base = dict(patient_id=f"P{p}", case_id="c1", key=key, split="test",
                        unit=unit if key == "rest.incisor_display" else "ratio")
            rows += [dict(base, rater="doctor_a", value=truth), dict(base, rater="model", value=truth + rng.normal(0, noise))]
    rows.append(dict(patient_id="P0", case_id="c2", key="rest.incisor_display", unit="mm", rater="model", value=1.0,
                     split="test"))
    rows.append(dict(patient_id="P0", case_id="c2", key="rest.incisor_display", unit="ratio", rater="doctor_a",
                     value=0.1, split="test"))  # different units: never paired
    tables = {"continuous": E.table_from_records("continuous", rows)}
    icc = _run(tables, "continuous.exposures.icc")
    loa = _run(tables, "continuous.exposures.loa")
    main = icc["continuous.exposures.icc[rest.incisor_display]"]
    assert main.status == "pass" and main.n_items == 24 and main.details["unit"] == "mm"
    assert any("different units" in n for n in main.notes)
    assert icc["continuous.exposures.icc[rest.incisor_display:ratio]"].status == "info"
    assert loa["continuous.exposures.loa[rest.incisor_display]"].status == "pass"
    assert loa["continuous.exposures.loa[rest.incisor_display:ratio]"].status == "info"
    # a mm key with no calibrated pair cannot be judged in mm: not evaluated, ratio values reported only
    assert icc["continuous.exposures.icc[smile.gingival_display]"].status == "not_evaluated"
    assert loa["continuous.exposures.loa[smile.gingival_display]"].status == "not_evaluated"
    assert loa["continuous.exposures.loa[smile.gingival_display:ratio]"].status == "info"


def test_subgroup_rule_failure():
    rows = []
    for p in range(80):
        cam = "phone" if p < 2 else "dslr"
        for j in range(25):
            wrong = p < 2 and (p * 25 + j) < 15  # 15 errors, all in the phone subgroup (n = 50)
            rows.append(dict(patient_id=f"P{p:02d}", image_id=f"i{j}", task="visible_side", y_true="right",
                             y_pred="left" if wrong else "right", split="test", camera=cam))
    r = _run(_cls(rows), "visible_side.accuracy")["visible_side.accuracy"]
    assert r.value == pytest.approx(0.9925)
    assert _check(r, "point").passed is True
    sub = _check(r, "subgroup")
    assert sub.passed is False and "camera=phone" in sub.detail
    phone = next(g for g in r.subgroups if g.level == "phone")
    assert phone.judged and phone.n == 50 and phone.value == pytest.approx(0.7)
    assert phone.limit == pytest.approx(0.9925 * 0.8)
    assert r.status == "fail"


def test_subgroups_below_minimum_size_are_not_judged():
    rows = [dict(patient_id=f"P{p:02d}", image_id=f"i{j}", task="visible_side", y_true="right",
                 y_pred="left" if (p == 0 and j < 5) else "right", split="test",
                 camera="phone" if p == 0 else "dslr") for p in range(60) for j in range(10)]
    r = _run(_cls(rows), "visible_side.accuracy")["visible_side.accuracy"]
    phone = next(g for g in r.subgroups if g.level == "phone")
    assert phone.n == 10 and not phone.judged and phone.passed is None
    assert _check(r, "subgroup").passed is True


def _parity_rows(n_patients, n_images=2, *, undetermined=lambda p, j: False, wrong=lambda p, j: False,
                 has_stl=1, broken_mirror=lambda p, j: False):
    rows, flip = [], {"direct": "mirrored", "mirrored": "direct"}
    for p in range(n_patients):
        for j in range(n_images):
            truth = "direct" if (p + j) % 2 else "mirrored"
            pred = "undetermined" if undetermined(p, j) else (flip[truth] if wrong(p, j) else truth)
            for m in (0, 1):
                lab = truth if m == 0 else flip[truth]
                yp = pred if m == 0 or pred == "undetermined" else flip[pred]
                if m == 1 and broken_mirror(p, j):
                    yp = pred                                  # the copy is decided like the original: not mirrored
                rows.append(dict(patient_id=f"P{p}", image_id=f"i{j}", task="parity", y_true=lab, split="test",
                                 y_pred=yp, mirrored=m, has_stl=has_stl))
    return rows


def test_parity_coverage_failure():
    rows = _parity_rows(130, undetermined=lambda p, j: p < 30 and j == 0)   # 60 of 520 rows -> coverage 88.5 %
    r = _run(_cls(rows), "parity.with_stl.error_rate")["parity.with_stl.error_rate"]
    assert r.value == 0.0 and _check(r, "point").passed is True        # no error among accepted decisions
    assert _check(r, "cp_upper").passed is True                        # 0/130 cases -> CP upper 2.8 % <= 3 %
    assert _check(r, "mirror_pairs").passed is True and _check(r, "mirror_equivariance").passed is True
    cov = _check(r, "coverage")
    assert cov.passed is False and cov.value == pytest.approx(460 / 520)
    assert r.status == "fail" and r.n_items == 460


@pytest.mark.parametrize("n_patients,passes", [(15, False), (30, False), (121, False), (122, True)])
def test_costly_error_rule_counts_cases_not_rows(n_patients, passes):
    """Audit E13: 15 patients x 5 images and their mirrored copies, no error, passed the parity gate (150 rows,
    CP upper 2.4 %); counted per case the bound is 21.8 % for 15 and 11.6 % for 30 patients."""
    r = _run(_cls(_parity_rows(n_patients, 5)), "parity.with_stl.error_rate")["parity.with_stl.error_rate"]
    cp = _check(r, "cp_upper")
    assert cp.passed is passes and r.details["error_rate_cp"]["unit"] == "case"
    assert r.details["error_rate_cp"]["n"] == n_patients                     # copies are not decisions
    assert r.details["error_rate_cp"]["n_images"] == 5 * n_patients
    assert r.details["error_rate_cp"]["cases_needed_without_error"] == 122
    if n_patients == 15:
        assert cp.value == pytest.approx(0.218, abs=0.001) and _check(r, "min_cases").passed is False
    if n_patients == 30:
        assert cp.value == pytest.approx(0.116, abs=0.001)
    assert (r.status == "pass") is passes


def test_a_case_with_several_wrong_images_is_one_error():
    rows = _parity_rows(130, 5, wrong=lambda p, j: p == 7)                   # all five images of one case wrong
    r = _run(_cls(rows), "parity.with_stl.error_rate")["parity.with_stl.error_rate"]
    d = r.details["error_rate_cp"]
    assert (d["k"], d["n"], d["k_images"], d["n_images"]) == (1, 130, 5, 650)
    assert _check(r, "cp_upper").passed is False                             # 1/130 -> 4.2 % > 3 %


def test_mirrored_copies_must_mirror_the_decision():
    rows = _parity_rows(130, broken_mirror=lambda p, j: p == 3 and j == 1)
    r = _run(_cls(rows), "parity.with_stl.error_rate")["parity.with_stl.error_rate"]
    eq = _check(r, "mirror_equivariance")
    assert eq.passed is False and eq.value == 1.0 and r.status == "fail"


def test_parity_without_stl_reports_coverage_and_checks_mirrors():
    rows = [dict(patient_id="P1", image_id="i1", task="parity", y_true="direct", y_pred="undetermined", split="test",
                 mirrored=0, has_stl=0),
            dict(patient_id="P1", image_id="i2", task="parity", y_true="direct", y_pred="direct", split="test",
                 mirrored=0, has_stl=0)]
    r = _run(_cls(rows), "parity.without_stl.error_rate")["parity.without_stl.error_rate"]
    cov = _check(r, "coverage")
    assert cov.required is False and cov.value == 0.5
    assert _check(r, "mirror_pairs").passed is False  # originals without their mirrored copies
    assert r.status == "fail"


def test_relative_threshold_uses_inter_expert_ceiling():
    rows = []
    rng = np.random.default_rng(0)
    for p in range(12):
        for name in ("pu_r", "pu_l", "sn", "sto"):
            xt, yt = rng.uniform(0, 1000, 2)
            base = dict(patient_id=f"P{p}", image_id="rest", name=name, x_true=xt, y_true=yt, x_pred=xt + 4.0,
                        y_pred=yt, crop_scale=0.5, norm_px=500.0, split="test")
            rows.append(dict(base, rater_true="doctor_a"))
            if p < 6:
                rows.append(dict(base, x_true=xt, y_true=yt + 5.0, rater_true="doctor_b"))  # 5 px apart
    tables = {"landmarks": E.table_from_records("landmarks", rows)}
    r = _run(tables, "face_landmarks.mre_px")["face_landmarks.mre_px"]
    assert r.value == pytest.approx(2.0)                   # 4 px image error x 0.5 crop scale
    assert r.threshold == pytest.approx(1.2 * 2.5)         # ceiling 5 px x 0.5 = 2.5 crop px
    assert r.status == "pass"
    tight = _run(tables, "face_landmarks.mre_px", inter_expert={"face_landmarks_mre_px": 1.0})["face_landmarks.mre_px"]
    assert tight.threshold == pytest.approx(1.2) and tight.status == "fail"
    single = {"landmarks": E.table_from_records("landmarks", [r_ for r_ in rows if r_["rater_true"] == "doctor_a"])}
    none = _run(single, "face_landmarks.mre_px")["face_landmarks.mre_px"]
    assert none.status == "not_evaluated"                  # no ceiling: cannot be judged


def test_categorical_kappa_relative_rule():
    rows = []
    for p in range(20):
        truth = ["low", "average", "high"][p % 3]
        base = dict(patient_id=f"P{p}", case_id="c1", key="smile.lip_line", split="test")
        model = "average" if p % 4 == 0 else truth
        rows += [dict(base, rater="doctor_a", value=truth), dict(base, rater="model", value=model),
                 dict(base, rater="doctor_b", value=truth)]  # doctors agree perfectly -> ceiling 1.0
    tables = {"categorical": E.table_from_records("categorical", rows, ordinal_levels=ORDINAL)}
    r = _run(tables, "categorical.kappa", ordinal_levels=ORDINAL)["categorical.kappa[smile.lip_line]"]
    assert r.details["weights"] == "linear"
    assert _check(r, "point").passed is True               # kappa >= 0.60
    rel = _check(r, "relative_to_inter_expert")            # but < 0.9 x 1.0
    assert rel.passed is False and rel.threshold == pytest.approx(0.9)


def test_missing_table_is_not_evaluated_and_verdict_incomplete():
    results = G.evaluate_all({}, {"stage": "mvp", "split": "test", "n_boot": 5}, _gates("masks.dice", "rotation.accuracy"))
    assert {r.status for r in results} == {"not_evaluated"}
    assert G.summarize(results)["verdict"] == "INCOMPLETE"


def test_abstention_tuning_refuses_test_split_and_evaluates_out_of_sample():
    rows = []
    for p in range(24):
        for split, prefix in (("val", "V"), ("test", "T")):
            for j in range(10):
                wrong = j == 0
                rows.append(dict(patient_id=f"{prefix}{p}", key="smile.arc", correct=int(not wrong), split=split,
                                 confidence=0.1 if wrong else 0.5 + j / 100))
    dec = E.table_from_records("decisions", rows)
    with pytest.raises(G.TestSplitTuningError):
        G.tune_abstention_thresholds(dec, split="test")
    tuned = G.tune_abstention_thresholds(dec, split="val")
    assert tuned["smile.arc"]["threshold"] == pytest.approx(0.51) and tuned["smile.arc"]["n_patients"] == 24
    r = _run({"decisions": dec}, "undetermined.precision")["undetermined.precision[smile.arc]"]
    assert r.status == "pass" and r.value == 1.0
    assert _check(r, "coverage").value == pytest.approx(0.9)
    assert r.details["threshold_source"] == "tuned on the validation split"
    # fewer than 20 validation patients: the protocol check fails
    few = E.table_from_records("decisions", [x for x in rows if x["split"] == "test" or x["patient_id"] < "V2"])
    r2 = _run({"decisions": few}, "undetermined.precision")["undetermined.precision[smile.arc]"]
    assert _check(r2, "val_patients").passed is False


def test_v1_and_v2_evaluators():
    rng = np.random.default_rng(5)
    cls_rows, seg, fdi, lm, cont, cat, reg = [], [], [], [], [], [], []
    for p in range(40):
        pid = f"P{p:02d}"
        for code, n_fp in (("GINGIVAL_RECESSION", 0), ("WHITE_SPOT", 1)):
            for j in range(4):
                truth = int(j == 0)
                pred = 1 if (truth or (j == 1 and p % 4 < 3 and n_fp)) else 0  # WHITE_SPOT: 30 false alarms
                cls_rows.append(dict(patient_id=pid, image_id=f"i{j}", task=f"tissue_flag:{code}", y_true=truth,
                                     y_pred=pred, split="test"))
        seg.append(dict(patient_id=pid, image_id="occ", view_type="io_occlusal", cls="tooth", tp=950, fp=50, fn=50,
                        split="test"))
        seg.append(dict(patient_id=pid, image_id="buc", view_type="io_buccal", cls="tooth", tp=800, fp=200, fn=200,
                        split="test"))
        for s in range(5):
            fdi.append(dict(patient_id=pid, image_id="occ", segment_id=f"s{s}", fdi_true=11 + s, has_stl=1,
                            fdi_pred=11 + s if (p * 5 + s) % 50 else 21, split="test"))           # 98 % correct
            fdi.append(dict(patient_id=pid, image_id="buc", segment_id=f"s{s}", fdi_true=11 + s, has_stl=0,
                            fdi_pred=11 + s if (p * 5 + s) % 10 else "undetermined", split="test"))  # 90 %
        for name in ("g_s", "prn", "sn", "ls", "pog_s"):
            xt, yt = rng.uniform(0, 1000, 2)
            base = dict(patient_id=pid, image_id="prof", name=name, x_true=xt, y_true=yt, x_pred=xt + 2.0, y_pred=yt,
                        crop_scale=0.5, norm_px=400.0, landmark_set="profile", split="test")
            lm.append(dict(base, rater_true="doctor_a"))
            if p < 15:
                lm.append(dict(base, x_true=xt + 3.0, rater_true="doctor_b"))
        truth = rng.normal(105.0, 10.0)
        base = dict(patient_id=pid, case_id="c1", key="profile.nasolabial_angle", unit="deg", split="test")
        cont += [dict(base, rater="doctor_a", value=truth), dict(base, rater="model", value=truth + rng.normal(0, 1.0)),
                 dict(base, rater="doctor_b", value=truth + rng.normal(0, 2.0))]
        tp_true = rng.normal(0.0, 2.0)
        base = dict(patient_id=pid, case_id="c1", key="registration.tooth_point.ie_11", unit="mm", split="test")
        cont += [dict(base, rater="doctor_a", value=tp_true), dict(base, rater="model", value=tp_true + rng.normal(0, 0.1))]
        present = p % 2 == 0
        model = "present" if present and p not in (0, 2) else "absent"   # 2 of 20 crossbites missed
        base = dict(patient_id=pid, case_id="c1", key="occlusion.crossbite.posterior", split="test")
        cat += [dict(base, rater="doctor_a", value="present" if present else "absent"), dict(base, rater="model", value=model)]
        reg.append(dict(patient_id=pid, image_id="occ", kind="synthetic", rot_err_deg=0.5, trans_err_mm=0.6, split="test"))
        reg.append(dict(patient_id=pid, image_id="occ", kind="clinical", fdi=11, iou=0.9, split="test"))
    tables = {
        "classification": E.table_from_records("classification", cls_rows),
        "segmentation": E.table_from_records("segmentation", seg),
        "fdi": E.table_from_records("fdi", fdi),
        "landmarks": E.table_from_records("landmarks", lm),
        "continuous": E.table_from_records("continuous", cont),
        "categorical": E.table_from_records("categorical", cat),
        "registration": E.table_from_records("registration", reg),
    }
    ids = ("tissue_flags.specificity", "tooth_segmentation.dice.frontal", "tooth_segmentation.dice.occlusal",
           "tooth_segmentation.dice.buccal", "tooth_numbering.fdi_accuracy.with_stl",
           "tooth_numbering.fdi_accuracy.without_stl", "profile_landmarks.mre_px", "continuous_v1.icc",
           "continuous_v1.loa", "categorical.crossbite_open_bite.sensitivity",
           "categorical.crossbite_open_bite.specificity", "registration.synthetic.rotation_error",
           "registration.synthetic.translation_error", "registration.clinical.iou_per_tooth",
           "registration.tooth_points.icc", "registration.tooth_points.loa")
    res = _run(tables, *ids, stage="v2")
    status = {k: v.status for k, v in res.items()}
    assert status["tissue_flags.specificity[tissue_flag:GINGIVAL_RECESSION]"] == "pass"
    white = res["tissue_flags.specificity[tissue_flag:WHITE_SPOT]"]
    assert white.status == "fail" and white.value == pytest.approx(0.75)
    assert white.details["ui_action"] == "hide in UI" and _check(white, "sensitivity").required is False
    assert status["tooth_segmentation.dice.frontal"] == "not_evaluated"
    assert status["tooth_segmentation.dice.occlusal"] == "pass"
    assert res["tooth_segmentation.dice.buccal"].value == pytest.approx(0.8) and status["tooth_segmentation.dice.buccal"] == "fail"
    assert res["tooth_numbering.fdi_accuracy.with_stl"].value == pytest.approx(0.98)
    assert status["tooth_numbering.fdi_accuracy.with_stl"] == "pass"
    assert status["tooth_numbering.fdi_accuracy.without_stl"] == "fail"
    prof = res["profile_landmarks.mre_px"]
    assert prof.value == pytest.approx(1.0) and prof.threshold == pytest.approx(1.2 * 1.5) and prof.status == "pass"
    loa = res["continuous_v1.loa[profile.nasolabial_angle]"]
    assert loa.status == "pass" and "x inter-expert" in loa.threshold_text
    assert status["continuous_v1.icc[profile.nasolabial_angle]"] == "pass"
    assert status["continuous_v1.icc[occlusion.overjet*]"] == "not_evaluated"
    sens = res["categorical.crossbite_open_bite.sensitivity[occlusion.crossbite.posterior]"]
    assert sens.value == pytest.approx(0.9) and sens.status == "pass"
    assert res["categorical.crossbite_open_bite.specificity[occlusion.crossbite.posterior]"].value == 1.0
    for rid in ("registration.synthetic.rotation_error", "registration.synthetic.translation_error",
                "registration.clinical.iou_per_tooth", "registration.tooth_points.icc[registration.tooth_point.ie_11]",
                "registration.tooth_points.loa[registration.tooth_point.ie_11]"):
        assert status[rid] == "pass", rid


def test_load_gates_stage_resolution():
    mvp = {g.id: g for g in G.load_gates(GATES, "mvp")}
    v1 = {g.id: g for g in G.load_gates(GATES, "v1")}
    v2 = {g.id: g for g in G.load_gates(GATES, "v2")}
    assert mvp["protocol.test_patients"].threshold == 30 and v1["protocol.test_patients"].threshold == 60
    assert mvp["parity.with_stl.error_rate"].params["cp_factor"] == 3.0
    assert v1["parity.with_stl.error_rate"].params["cp_factor"] == 1.5
    assert v2["parity.with_stl.error_rate"].params["cp_factor"] == 1.5     # inherited
    assert "tissue_flags.specificity" not in mvp and "tissue_flags.specificity" in v1
    assert "registration.synthetic.rotation_error" in v2 and "registration.synthetic.rotation_error" not in v1
    assert isinstance(v1["profile_landmarks.mre_px"].threshold, G.RelativeThreshold)
    assert "masks.dice" in v2  # MVP gates keep applying at later stages


def test_load_gates_rejects_bad_definitions(tmp_path):
    p = tmp_path / "gates.yaml"
    p.write_text("gates:\n  - {id: a, component: c, type: nope, threshold: 1}\n", encoding="utf-8")
    with pytest.raises(E.ConfigError, match="unknown type"):
        G.load_gates(p, "mvp")
    p.write_text("gates:\n  - {id: a, component: c, type: latency, scenario: qc_image}\n", encoding="utf-8")
    with pytest.raises(E.ConfigError, match="no threshold"):
        G.load_gates(p, "mvp")
