"""Regression tests for the Phase 1 independent review: dates in outside text, failures in compare,
content leakage in bench, label status on import, raw names in messages, v1 view in scoring,
model outputs marked auto, and the CLI paths not covered elsewhere."""

import csv
import json
import shutil
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply, write_labels_json
from alignerseg.synth import generate_jaw
from dentalseg import bench as bm
from dentalseg import compare as cp
from dentalseg import document as dm
from dentalseg import pipeline as pl
from dentalseg.cli import main
from dentalseg.validate import self_test, validate

ROOT = Path(__file__).resolve().parents[2]
CKPT = ROOT / "models" / "teeth3ds_v1.pt"


class Fake:
    def __init__(self, fdi, V, F):
        self.fdi, self.frame = fdi, estimate_frame(V, F)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        teeth = [{"fdi": int(c), "confidence": 0.9} for c in np.unique(self.fdi) if c]
        return {"labels": self.fdi.copy(), "frame": self.frame,
                "report": {"teeth": teeth, "auto_fixes": ["re-split 31 on 2026_11_15"],
                           "flags": ["something new from 2026-11-15"], "orientation": dict(self.frame.quality)}}


@pytest.fixture(scope="module")
def arch(tmp_path_factory):
    d = tmp_path_factory.mktemp("arch")
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(3))
    fdi = class_to_fdi(cls, "lower")
    save_ply(d / "AAAAAAAA_lower.ply", V, F)
    return d, V, F, fdi


def test_schema_self_test_runs_in_pytest():
    assert self_test(ROOT / "tests" / "data" / "schema")


def test_dates_from_outside_never_break_a_document(arch, tmp_path):
    d, V, F, fdi = arch
    meta = {"name": "teeth3ds_v2_2026-11-15", "sha256": "0" * 64,
            "licence_note": "Teeth3DS+ under Udini's permission of 28.10.2026"}
    doc = pl.predict_scan(Fake(fdi, V, F), d / "AAAAAAAA_lower.ply", tmp_path, model_meta=meta)
    assert validate(doc)[0] == []
    assert doc["provenance"]["model"]["name"] == "teeth3ds_v2_<date>"
    assert doc["provenance"]["model"]["licence_note"].endswith("permission of <date>")
    assert doc["quality"]["auto_fixes"][0]["detail"] == "re-split 31 on <date>"
    assert any(f["reason"] == "something new from <date>" for f in doc["quality"]["flags"])


def _csv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def _pair(tmp_path, fail_cand=(), nan_cand=(), fail_base=()):
    base, cand = [], []
    for i in range(30):
        n = f"P{i:07d}_lower"
        row = {"name": n, "jaw": "lower", "failed": 0, "miou": 0.9, "tooth_identification": 1.0,
               "all_correct": 1.0, "boundary_assd_mm": 0.15}
        base.append(dict(row, failed=int(i in fail_base)))
        c = dict(row)
        if i in fail_cand:
            c.update(failed=1, miou="", tooth_identification="", all_correct="", boundary_assd_mm="")
        if i in nan_cand:
            c["boundary_assd_mm"] = "nan"
        cand.append(c)
    _csv(tmp_path / "b.csv", base)
    _csv(tmp_path / "c.csv", cand)
    return tmp_path / "b.csv", tmp_path / "c.csv"


def test_candidate_failures_make_it_worse_on_every_metric(tmp_path):
    b, c = _pair(tmp_path, fail_cand=(0, 1))
    r = cp.compare(b, c, n_boot=500)
    assert r["failed_in_candidate_only"] == ["P0000000_lower", "P0000001_lower"]
    assert all(m["not_worse"] is False and m["candidate_failures"] == 2 for m in r["metrics"].values())
    assert set(r["not_worse_failed"]) == set(r["metrics"])
    assert main(["compare", str(b), str(c), "--out", str(tmp_path / "c.md")]) == 2
    assert "Failed only in the candidate: **2**" in (tmp_path / "c.md").read_text()


def test_missing_candidate_value_is_a_failure_of_that_metric(tmp_path):
    b, c = _pair(tmp_path, nan_cand=(5,))
    r = cp.compare(b, c, n_boot=500)
    assert r["metrics"]["boundary_assd_mm"]["not_worse"] is False
    assert r["metrics"]["boundary_assd_mm"]["candidate_missing"] == ["P0000005_lower"]
    assert r["metrics"]["miou"]["not_worse"] is True and r["metrics"]["miou"]["n"] == 30


def test_baseline_only_failure_is_listed_not_blocking(tmp_path):
    b, c = _pair(tmp_path, fail_base=(3,))
    r = cp.compare(b, c, n_boot=500)
    assert r["failed_in_baseline_only"] == ["P0000003_lower"] and r["metrics"]["miou"]["not_worse"] is True
    m = cp.calibrate_margins(b, c, n_boot=500)
    assert m["_failures"]["run1_only"] == ["P0000003_lower"] and m["miou"]["proposal_valid"] is False


def test_reproduction_fails_on_any_failed_scan():
    s = {"miou": 0.885, "tooth_identification": 0.965, "boundary_assd_mm": 0.163, "boundary_hd95_mm": 1.09,
         "challenge_score": 0.971, "n_listed": 591}
    assert bm.reproduce(dict(s, n_failed=0), "teeth3ds_v1@t3d-test-591")["passed"]
    assert not bm.reproduce(dict(s, n_failed=1), "teeth3ds_v1@t3d-test-591")["passed"]


def test_scoring_uses_the_v1_view_of_2_0_ground_truth():
    V, F, cls, _ = generate_jaw("lower", np.random.default_rng(1), spacing=0.9)
    fdi = class_to_fdi(cls, "lower")
    gt = fdi.copy()
    gum = np.flatnonzero(gt == 0)
    gt[gum[:300]] = 100                  # base region (gingiva in v1)
    gt[gum[300:350]] = 255               # unknown (99 in v1: not scored)
    row = bm.score_row(V, F, {"labels": gt, "instances": None}, fdi)
    assert row["tooth_identification"] == 1.0 and row["all_correct"] == 1.0 and row["miou"] == pytest.approx(1.0)


def test_import_never_guesses_a_status_and_applies_conv11(arch):
    d, V, F, fdi = arch
    frame = estimate_frame(V, F)
    with pytest.raises(ValueError, match="no meta.status"):
        dm.from_v1({"jaw": "lower", "labels": fdi.tolist()}, V, F, scan_id="AAAAAAAA_lower", frame=frame)
    doc = dm.from_v1({"jaw": "lower", "labels": fdi.tolist()}, V, F, scan_id="AAAAAAAA_lower", frame=frame,
                     status_if_missing="auto")
    assert doc["meta"]["status"] == "auto"
    unedited = {"jaw": "lower", "labels": fdi.tolist(), "meta": {"status": "labeled", "edited_vertices": 0}}
    assert dm.from_v1(unedited, V, F, scan_id="AAAAAAAA_lower", frame=frame)["meta"]["status"] == "auto"
    with pytest.raises(ValueError):
        dm.from_v1(unedited, V, F, scan_id="Ivanov_Petro_lower", frame=frame)   # not an <ID>_<jaw> id
    with pytest.raises(ValueError, match="date"):
        dm.from_v1(unedited, V, F, scan_id="A20261031_lower", frame=frame)
    # the D-26 pattern cannot tell a bare surname from a pseudonym (KNOWN_ISSUES K-21)
    assert dm.SCAN_ID_RE.match("Ivanov_lower")


def test_cli_messages_never_repeat_a_raw_file_name(arch, tmp_path, capsys):
    d, V, F, fdi = arch
    raw = tmp_path / "Ivanov_Petro_lower.ply"
    shutil.copyfile(d / "AAAAAAAA_lower.ply", raw)
    write_labels_json(tmp_path / "lab.json", fdi, "lower", "x")
    assert main(["import-v1", str(tmp_path / "lab.json"), "--mesh", str(raw), "--out", str(tmp_path / "o")]) == 1
    out = capsys.readouterr().out
    assert "Ivanov" not in out and "Petro" not in out and "anonymised" in out
    if CKPT.exists() and find_spec("torch") is not None:
        assert main(["predict", str(raw), "--out", str(tmp_path / "p"), "--checkpoint", str(CKPT),
                     "--device", "cpu"]) == 1
        out = capsys.readouterr().out
        assert "Ivanov" not in out and "file 1 of 1 (.ply)" in out


def test_model_outputs_of_the_core_are_marked_auto(arch, tmp_path, monkeypatch):
    pytest.importorskip("torch")  # alignerseg.infer imports torch (optional extra `train`)
    import alignerseg.export as ex
    from alignerseg.infer import predict_file

    d, V, F, fdi = arch
    seen = {}
    monkeypatch.setattr(ex, "export_prediction", lambda *a, **k: seen.update(k))
    predict_file(Fake(fdi, V, F), d / "AAAAAAAA_lower.ply", "lower", tmp_path)
    assert seen["meta"] == {"status": "auto"}


def test_bench_content_check_catches_a_renamed_copy(arch, tmp_path, capsys):
    d, V, F, fdi = arch
    root = tmp_path / "raw"
    for name in ("TESTAAAA_lower", "COPYCCCC_lower"):
        (root / name).mkdir(parents=True)
        shutil.copyfile(d / "AAAAAAAA_lower.ply", root / name / f"{name}.ply")
        write_labels_json(root / name / f"{name}.json", fdi, "lower", name.split("_")[0])
    (tmp_path / "split.json").write_text(json.dumps({"train": ["COPYCCCC_lower"], "val": [], "test": []}))
    (tmp_path / "list.txt").write_text("TESTAAAA_lower\n")
    (tmp_path / "idx.csv").write_text("name,sha256,area_mm2,e1,e2,e3\n")
    from dentalseg.leakage import LeakageError

    with pytest.raises(LeakageError, match="identical files"):
        main(["bench", "--checkpoint", "never-loaded.pt", "--list", str(tmp_path / "list.txt"),
              "--out", str(tmp_path / "b"), "--data-root", str(root), "--train-split", str(tmp_path / "split.json"),
              "--leakage-index", str(tmp_path / "idx.csv")])


@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
def test_bench_counts_an_allowed_copy_and_keeps_it_out_of_the_clean_subset(arch, tmp_path):
    """G-25: an official split holding the same scan under two IDs is benchmarked only with the explicit
    allowance; the copy is counted, listed and outside the patient-clean subset, together with its other jaw."""
    d, V, F, fdi = arch
    root = tmp_path / "raw"
    # TESTAAAA_lower and COPYCCCC_lower are the same scan; the other two differ in size, so in content
    for name, scale in (("TESTAAAA_lower", 1.0), ("TESTAAAA_upper", 1.02), ("COPYCCCC_lower", 1.0),
                        ("OTHERBBB_lower", 0.98)):
        (root / name).mkdir(parents=True)
        save_ply(root / name / f"{name}.ply", V * scale, F)
        write_labels_json(root / name / f"{name}.json", fdi, "lower", name.split("_")[0])
    (tmp_path / "split.json").write_text(json.dumps({"train": ["COPYCCCC_lower"], "val": [], "test": []}))
    (tmp_path / "list.txt").write_text("TESTAAAA_lower\nTESTAAAA_upper\nOTHERBBB_lower\n")
    (tmp_path / "idx.csv").write_text("name,sha256,area_mm2,e1,e2,e3\n")
    common = ["bench", "--checkpoint", str(CKPT), "--device", "cpu", "--list", str(tmp_path / "list.txt"),
              "--data-root", str(root), "--train-split", str(tmp_path / "split.json"),
              "--leakage-index", str(tmp_path / "idx.csv"), "--allow-patient-overlap", "per-scan split"]
    from dentalseg.leakage import LeakageError

    with pytest.raises(LeakageError, match="identical files"):
        main(common + ["--out", str(tmp_path / "refused")])
    assert main(common + ["--out", str(tmp_path / "b"), "--allow-content-duplicates", "official split, G-25"]) == 0
    s = json.loads((tmp_path / "b" / "summary.json").read_text())
    assert s["leakage"]["test_scans_with_same_content_in_training"] == 1
    assert s["leakage"]["content_duplicates_allowed"] == "official split, G-25"
    assert (tmp_path / "b" / "same_content_in_training.txt").read_text().split() == ["TESTAAAA_lower"]
    assert (tmp_path / "b" / "patient_clean.txt").read_text().split() == ["OTHERBBB_lower"]
    assert "same content under another name in training" in (tmp_path / "b" / "summary.md").read_text()


@pytest.mark.skipif(not CKPT.exists() or find_spec("torch") is None, reason="needs models/teeth3ds_v1.pt and torch")
def test_cli_bench_summarize_lists_handedness_margins_and_v1_round_trip(tmp_path, capsys):
    rng = np.random.default_rng(8)
    root = tmp_path / "raw"
    names = ["SYNAAAAA_lower", "SYNAAAAA_upper", "SYNBBBBB_lower"]
    for n in names:
        jaw = n.split("_")[1]
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=0.9)
        (root / n).mkdir(parents=True)
        save_ply(root / n / f"{n}.ply", V, F)
        write_labels_json(root / n / f"{n}.json", class_to_fdi(cls, jaw), jaw, n.split("_")[0])
    sd = tmp_path / "split"
    sd.mkdir()
    (sd / "training_upper.txt").write_text("SYNAAAAA_upper\n")
    (sd / "training_lower.txt").write_text("SYNAAAAA_lower\n")
    (sd / "testing_upper.txt").write_text("\n")
    (sd / "testing_lower.txt").write_text("SYNBBBBB_lower\n")
    assert main(["official-lists", "--split-dir", str(sd), "--out", str(tmp_path / "lists")]) == 0
    assert (tmp_path / "lists" / "official_test.txt").read_text().split() == ["SYNBBBBB_lower"]
    lst = tmp_path / "all.txt"
    lst.write_text("\n".join(names) + "\n")
    common = ["--checkpoint", str(CKPT), "--device", "cpu", "--list", str(lst), "--data-root", str(root)]
    assert main(["bench", *common, "--out", str(tmp_path / "b1")]) == 0
    assert main(["bench", *common, "--out", str(tmp_path / "b2"), "--mode", "dentalseg"]) == 0
    s = json.loads((tmp_path / "b1" / "summary.json").read_text())
    assert s["n_listed"] == 3 and s["n_failed"] == 0 and len(s["list_sha256"]) == 64
    sub = tmp_path / "sub.txt"
    sub.write_text("SYNBBBBB_lower\n")
    assert main(["summarize", "--per-scan", str(tmp_path / "b1" / "per_scan.csv"), "--list", str(sub),
                 "--out", str(tmp_path / "s")]) == 0
    assert json.loads((tmp_path / "s" / "summary.json").read_text())["n_listed"] == 1
    assert main(["calibrate-margins", str(tmp_path / "b1" / "per_scan.csv"), str(tmp_path / "b2" / "per_scan.csv"),
                 "--out", str(tmp_path / "m.json")]) == 0
    assert "miou" in json.loads((tmp_path / "m.json").read_text())
    assert main(["verify-handedness", "--list", str(lst), "--data-root", str(root), "--out", str(tmp_path / "h")]) == 2
    h = json.loads((tmp_path / "h" / "handedness.json").read_text())
    assert h["upper"]["scans"] == 1 and h["lower"]["scans"] == 2 and not h["conv02_pass"]   # < 50 per jaw
    # predict -> export-v1 -> import-v1 through the CLI
    n = "SYNAAAAA_lower"
    assert main(["predict", str(root / n / f"{n}.ply"), "--out", str(tmp_path / "p"), "--checkpoint", str(CKPT),
                 "--device", "cpu"]) == 0
    assert main(["validate", str(tmp_path / "p" / f"{n}.json")]) == 0
    assert main(["export-v1", str(tmp_path / "p" / f"{n}.json"), "--out", str(tmp_path / "v1")]) == 0
    assert main(["import-v1", str(tmp_path / "v1" / f"{n}.json"), "--mesh", str(root / n / f"{n}.ply"),
                 "--out", str(tmp_path / "back")]) == 0
    back = json.loads((tmp_path / "back" / f"{n}.json").read_text())
    assert back["meta"]["status"] == "auto"                    # model output stays model output
