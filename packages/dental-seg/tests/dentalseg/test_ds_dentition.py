"""Audit P1-02 / G-55: a scan declared mixed or primary dentition gets a refusal document - deferred, no teeth, no
numbers - and the network never runs on it; the stage is declared for a run or per scan in a list; a scan with no
declaration is numbered as a permanent dentition, as before (K-38), and the run says that nothing was declared.

The audit's acceptance asked for "a synthetic arch with primary widths -> flag". Under G-55 nothing reads widths
(no sourced thresholds), so the flag follows the declaration and the synthetic arch is used as it is."""

import argparse
import csv
import json
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import pipeline as pl
from dentalseg.cli import _dentition_list, main
from dentalseg.validate import validate

ROOT = Path(__file__).resolve().parents[2]
CKPT = ROOT / "models" / "teeth3ds_v1.pt"


class Fake:
    """Returns the true labels and counts its calls, so a test can tell whether the network ran."""

    def __init__(self, fdi, V, F):
        self.fdi, self.frame, self.calls = fdi, estimate_frame(V, F), 0

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        self.calls += 1
        teeth = [{"fdi": int(c), "confidence": 0.95} for c in np.unique(self.fdi) if c]
        return {"labels": self.fdi.copy(), "frame": self.frame,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}}


@pytest.fixture(scope="module")
def arch(tmp_path_factory):
    d = tmp_path_factory.mktemp("arch")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(5))
    fdi = class_to_fdi(cls, "lower")
    save_ply(d / "DDDDDDDD_lower.ply", V, F)
    save_ply(d / "EEEEEEEE_lower.ply", V, F)
    return d, V, F, fdi


@pytest.mark.parametrize("stage", ["mixed", "primary"])
def test_a_declared_child_dentition_gets_a_refusal_without_numbers(arch, tmp_path, stage):
    d, V, F, fdi = arch
    m = Fake(fdi, V, F)
    doc = pl.predict_scan(m, d / "DDDDDDDD_lower.ply", tmp_path, dentition=stage)
    assert m.calls == 0                                           # the network never ran
    assert validate(doc)[0] == []
    assert doc["teeth"] == [] and set(doc["labels"]) == {255}     # no tooth, no number
    (flag,) = [f for f in doc["quality"]["flags"] if f["code"] == "primary_permanent_ambiguous"]
    assert flag["severity"] == "refuse" and flag["target"] == "scan"
    assert f"declared {stage} dentition" in flag["reason"] and "(55 as 15)" in flag["reason"]
    assert doc["meta"]["deferred_reason"] == "primary_or_supernumerary" and "deferred" in doc["tags"]
    v1 = json.loads((tmp_path / "DDDDDDDD_lower.v1.json").read_text())
    assert set(v1["labels"]) == {99} and "deferred" in v1["tags"]  # never trains, never scores, preprocess skips it


@pytest.mark.parametrize("stage", ["permanent", None])
def test_a_permanent_or_undeclared_dentition_is_numbered_as_before(arch, tmp_path, stage):
    d, V, F, fdi = arch
    m = Fake(fdi, V, F)
    doc = pl.predict_scan(m, d / "DDDDDDDD_lower.ply", tmp_path, dentition=stage)
    assert m.calls >= 1 and validate(doc)[0] == []
    assert len(doc["teeth"]) == len(set(np.unique(fdi)) - {0})
    assert "primary_permanent_ambiguous" not in [f["code"] for f in doc["quality"]["flags"]]
    assert doc["meta"]["deferred_reason"] is None                 # K-38: an undeclared child's scan looks like this


def test_only_the_three_stages_are_taken_not_an_age(arch, tmp_path):
    d, V, F, fdi = arch
    with pytest.raises(ValueError, match="dentition must be one of"):
        pl.predict_scan(Fake(fdi, V, F), d / "DDDDDDDD_lower.ply", tmp_path, dentition="9 years")
    with pytest.raises(SystemExit):
        main(["predict", str(d), "--out", str(tmp_path / "p"), "--checkpoint", str(tmp_path / "none.pt"),
              "--dentition", "adult"])


def test_a_bad_list_stops_the_run_before_the_model_loads(arch, tmp_path, capsys):
    d, _, _, _ = arch
    lst = tmp_path / "dentition.csv"
    lst.write_text("name,dentition\nDDDDDDDD_lower,9 years\n")
    assert main(["predict", str(d), "--out", str(tmp_path / "p"), "--checkpoint", str(tmp_path / "none.pt"),
                 "--dentition-list", str(lst)]) == 2
    out = capsys.readouterr().out
    assert "row 2: the stage must be one of permanent, mixed, primary" in out and "DDDDDDDD" not in out
    assert not (tmp_path / "p").exists()


def test_the_run_says_when_nothing_is_declared(capsys):
    names = ["DDDDDDDD_lower", "EEEEEEEE_lower"]
    assert _dentition_list(argparse.Namespace(dentition=None, dentition_list=None), names) == {}
    assert "note: dentition stage not declared" in capsys.readouterr().out
    _dentition_list(argparse.Namespace(dentition="permanent", dentition_list=None), names)
    assert capsys.readouterr().out == ""


@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
def test_cli_takes_the_stage_per_scan_and_logs_the_refusal(arch, tmp_path, capsys):
    d, _, _, _ = arch
    lst = tmp_path / "dentition.csv"
    lst.write_text("name,dentition\nDDDDDDDD_lower.ply,mixed\nZZZZZZZZ_upper,primary\n")
    out = tmp_path / "p"
    assert main(["predict", str(d), "--out", str(out), "--checkpoint", str(CKPT), "--device", "cpu",
                 "--dentition-list", str(lst)]) == 0
    text = capsys.readouterr().out
    assert "dentition list: 1 of 2 scans listed (mixed 1); 1 listed names match no scan of this run" in text
    assert "REFUSED  DDDDDDDD_lower: 0 teeth" in text and "note: dentition stage not declared" not in text
    with open(out / "refusals.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert [(r["scan_id"], r["code"]) for r in rows] == [("DDDDDDDD_lower", "primary_permanent_ambiguous")]
    child = json.loads((out / "DDDDDDDD_lower.json").read_text())
    other = json.loads((out / "EEEEEEEE_lower.json").read_text())
    assert child["teeth"] == [] and child["meta"]["deferred_reason"] == "primary_or_supernumerary"
    assert other["teeth"] and other["meta"]["deferred_reason"] is None     # not listed: numbered as before
