"""Markdown / JSON validation report and the `tune` / `run` CLI round trip."""
import csv
import json
import math
import sys
from pathlib import Path

import pytest
import yaml

try:
    import photoanalysis  # noqa: F401
except ModuleNotFoundError:  # source checkout without installation
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from photoanalysis.evaluation import cli
from photoanalysis.evaluation import gates as G
from photoanalysis.evaluation import report as R

GATES = Path(__file__).resolve().parents[2] / "evaluation" / "gates.yaml"


def _results():
    ok = G.GateResult(name="view.accuracy", component="view_classifier", metric="accuracy", value=0.99,
                      ci=(0.98, 1.0), threshold=0.98, passed=True, n_patients=30, n_items=420, gate_id="view.accuracy",
                      op=">=", unit="proportion", stage="mvp", status="pass", threshold_text=">= 98.00%",
                      ci_method="patient bootstrap",
                      checks=[G.Check("point", 0.99, ">=", 0.98, True)],
                      subgroups=[G.SubgroupRow("camera", "phone", 40, 3, 0.95, 0.99, 0.792, True, True),
                                 G.SubgroupRow("camera", "tablet", 5, 1, 0.6, 0.99, 0.792, False, None)],
                      details={"confusion_matrix": {"true_labels": ["a", "b"], "pred_labels": ["a", "b", "undetermined"],
                                                    "matrix": [[5, 0, 1], [1, 4, 0]]},
                               "per_class": [{"class": "a", "recall": 5 / 6}, {"class": "b", "recall": 0.8}],
                               "mutual_confusion": {"a": "a", "b": "b", "n_a": 6, "n_b": 5, "a_as_b": 0, "b_as_a": 1,
                                                    "rate_a_as_b": 0.0, "rate_b_as_a": 0.2}})
    bad = G.GateResult(name="contact_points.width_rel_error.p95", component="contact_points", metric="p95",
                       value=math.inf, ci=None, threshold=0.04, passed=False, n_patients=30, n_items=60,
                       op="<=", unit="proportion", status="fail", threshold_text="<= 4.00%",
                       checks=[G.Check("point", math.inf, "<=", 0.04, False, True, "missing predictions")],
                       details={"nan_value": math.nan})
    missing = G.GateResult(name="masks.dice[gingiva]", component="semantic_masks", metric="dice", value=None, ci=None,
                           threshold=0.8, passed=None, n_patients=0, n_items=0, notes=["segmentation table not provided"],
                           status="not_evaluated")
    return [ok, bad, missing]


def _strict_json(path: Path):
    def reject(token):
        raise ValueError(f"non-standard JSON constant {token}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject)


def test_write_report_markdown_and_json(tmp_path):
    meta = {"run_id": "r1", "stage": "mvp", "split": "test", "n_boot": 2000, "seed": 0, "alpha": 0.05,
            "allow_unverified_test": True,
            "manifest": {"verified": False, "problems": ["P1/a.jpg: missing"], "entries": {("P1", "a")},
                         "n_files": 1, "n_patients": 1, "fingerprint": "ab" * 32, "manifest": "m.json"},
            "ceilings": [{"ceiling": "face_landmarks_mre_px", "key": None, "value": 2.5, "source": "run config"}],
            "abstention": {"source": "run config", "tuned": {"smile.arc": {"threshold": 0.4}}}}
    md_path, json_path = R.write_report(_results(), tmp_path / "out", meta)
    doc = _strict_json(json_path)  # NaN / infinity are written as null
    assert doc["format"] == R.REPORT_FORMAT and doc["summary"]["verdict"] == "FAIL"
    assert doc["results"][1]["value"] is None and doc["results"][1]["details"]["nan_value"] is None
    assert "entries" not in doc["meta"]["manifest"]
    assert doc["results"][0]["subgroups"][0]["level"] == "phone"
    md = md_path.read_text(encoding="utf-8")
    assert "DEVELOPMENT OVERRIDE" in md
    assert "**Verdict: FAIL** - 1 passed, 1 failed, 0 errors, 1 not evaluated" in md
    assert "| PASS | view.accuracy | view_classifier | 99.00% | [98.00%, 100.00%] | >= 98.00% | 30 | 420 |" in md
    assert "- **contact_points.width_rel_error.p95** - `point`: inf vs <= 4.00%. missing predictions" in md
    assert "- **masks.dice[gingiva]** - not evaluated: segmentation table not provided" in md
    assert "| view.accuracy | camera | tablet | 5 | 1 | 60.00% | 99.00% | 79.20% | not judged (n too small) |" in md
    assert "| truth \\ pred | a | b | undetermined |" in md
    assert "Mutual confusion a / b" in md and "## Inter-expert ceilings" in md and "## Abstention thresholds" in md
    assert "NOT VERIFIED (1 problem(s))" in md


def test_format_value():
    assert R.format_value(0.98765, "proportion") == "98.77%"
    assert R.format_value(1.23456, "mm") == "1.2346 mm"
    assert R.format_value(42.0, "s") == "42.00 s"
    assert R.format_value(30.0, "count") == "30"
    assert R.format_value(None) == R.format_value(math.nan) == "n/a"
    assert R.format_value(math.inf, "proportion") == "inf"


def _write(path: Path, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_tune_then_run_with_tuned_thresholds(tmp_path):
    rows = []
    for p in range(25):
        for split, prefix in (("val", "V"), ("test", "T")):
            for j in range(10):
                rows.append(dict(patient_id=f"{prefix}{p}", key="smile.arc", confidence=0.1 if j == 0 else 0.5 + j / 100,
                                 correct=int(j != 0), split=split))
    _write(tmp_path / "decisions.csv", rows)
    cfg = {"stage": "mvp", "split": "val", "gates": str(GATES), "tables": {"decisions": "decisions.csv"}, "n_boot": 10}
    (tmp_path / "run.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert cli.main(["tune", "--config", str(tmp_path / "run.yaml"), "--out", str(tmp_path / "thr.yaml")]) == 0
    tuned = yaml.safe_load((tmp_path / "thr.yaml").read_text(encoding="utf-8"))
    assert tuned["thresholds"]["smile.arc"]["threshold"] == pytest.approx(0.51)
    cfg["abstention_thresholds"] = "thr.yaml"
    (tmp_path / "run2.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    # a validation-split run is a development run: protocol gates are not evaluated, so never PASS
    assert cli.main(["run", "--config", str(tmp_path / "run2.yaml"), "--out", str(tmp_path / "rep")]) == 1
    doc = json.loads((tmp_path / "rep" / "report.json").read_text(encoding="utf-8"))
    r = next(x for x in doc["results"] if x["name"] == "undetermined.precision[smile.arc]")
    assert r["status"] == "pass" and r["details"]["threshold_source"] == "run config"
    assert doc["summary"]["verdict"] == "INCOMPLETE"
    assert "validation split" in (tmp_path / "rep" / "report.md").read_text(encoding="utf-8")


def test_cli_errors_exit_with_code_2(tmp_path, capsys):
    (tmp_path / "run.yaml").write_text("stage: mvp\nsplit: test\ntables: {}\n", encoding="utf-8")
    # test split without a frozen manifest is refused before any evaluation
    assert cli.main(["run", "--config", str(tmp_path / "run.yaml"), "--out", str(tmp_path / "o")]) == 2
    assert "refusing to evaluate the test split" in capsys.readouterr().err
    (tmp_path / "bad.yaml").write_text("stage: mvp\ntables: {classification: missing.csv}\nsplit: val\n", encoding="utf-8")
    assert cli.main(["run", "--config", str(tmp_path / "bad.yaml"), "--out", str(tmp_path / "o")]) == 2
    assert "file not found" in capsys.readouterr().err
    assert cli.main(["--help"]) == 0
