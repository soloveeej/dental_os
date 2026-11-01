"""Whole pipeline on a handful of tiny synthetic scans: synth -> preprocess -> split -> train ->
predict -> evaluate. Checks plumbing and file outputs, not accuracy. About a minute on CPU."""

import json

import pytest

torch = pytest.importorskip("torch")


@pytest.mark.slow
def test_pipeline_end_to_end(tmp_path):
    from alignerseg.config import load_config
    from alignerseg.evaluate import evaluate
    from alignerseg.infer import InferConfig, Predictor, predict_file
    from alignerseg.io import load_mesh
    from alignerseg.preprocess import PrepConfig, preprocess_dataset
    from alignerseg.splits import make_split, write_split
    from alignerseg.synth import write_dataset
    from alignerseg.train import train

    raw, proc = tmp_path / "raw", tmp_path / "proc"
    names = write_dataset(raw, n_patients=5, seed=3, spacing=0.7)
    rows = preprocess_dataset(raw, proc, PrepConfig(target_faces=1200), workers=1)
    assert not [r for r in rows if r.get("error")]
    split = make_split(names, val_frac=0.2, test_frac=0.2, seed=0)
    write_split(tmp_path / "split.json", split)
    cfg = load_config(None, [
        f"data.processed_dirs=['{proc}']", f"data.split_file={tmp_path / 'split.json'}",
        "data.target_faces=1200", "train.epochs=2", "train.batch_size=2", "train.num_workers=0",
        "train.amp=none", f"train.out_dir={tmp_path / 'run'}", "train.log_every=0",
        "features.k_large=48",
    ])
    res = train(cfg)
    assert (tmp_path / "run" / "best.pt").exists() and (tmp_path / "run" / "last.pt").exists()
    # resume continues from the last epoch instead of starting over
    cfg["train"]["epochs"] = 3
    assert train(cfg)["last_epoch"] == 3

    pred = Predictor(tmp_path / "run" / "best.pt", device="cpu", cfg=InferConfig())
    scan = next(raw.rglob(f"{split['test'][0]}.obj"))
    out = predict_file(pred, scan, None, tmp_path / "pred")
    stem = scan.stem
    for f in (f"{stem}.json", f"{stem}_segmented.ply", f"{stem}_report.json", f"{stem}_preview.png"):
        assert (tmp_path / "pred" / f).exists(), f
    labels = json.loads((tmp_path / "pred" / f"{stem}.json").read_text())["labels"]
    assert len(labels) == len(out["labels"])
    # the experimental full-resolution refinement path runs as well
    mesh = load_mesh(scan)
    refiner = Predictor(tmp_path / "run" / "best.pt", device="cpu", cfg=InferConfig(refine_full=True))
    refined = refiner.predict(mesh.vertices, mesh.faces, out["report"]["jaw"], stem)
    assert len(refined["labels"]) == len(labels)

    # a weights-only export loads like a full checkpoint
    from alignerseg.train import export_model

    export_model(tmp_path / "run" / "best.pt", tmp_path / "model.pt")
    assert (tmp_path / "model.pt").stat().st_size < (tmp_path / "run" / "best.pt").stat().st_size
    summary = evaluate(tmp_path / "model.pt", [proc], tmp_path / "split.json", "test",
                       tmp_path / "eval", InferConfig(), device="cpu", render_worst=1)
    assert summary["n_scans"] == len(split["test"])
    assert (tmp_path / "eval" / "summary.md").exists()
    # the same pass scores the labels before renumbering and dumps the numbering features
    alt = json.loads((tmp_path / "eval" / "summary_no_renumber.json").read_text())
    assert alt["n_scans"] == summary["n_scans"] and "renumbered_scans" in summary
    assert (tmp_path / "eval" / "numbering_features.jsonl").exists()
    header = (tmp_path / "eval" / "per_scan.csv").read_text().splitlines()[0]
    for col in ("renumbered", "numbering_margin", "miou_no_renumber", "front_checks_agree"):
        assert col in header, col
    assert res["out_dir"]

    # a time budget shortens the run (and its learning-rate schedule) instead of overrunning
    cfg["train"].update({"epochs": 50, "time_budget_minutes": 0.02, "out_dir": str(tmp_path / "budget")})
    res_b = train(cfg)
    assert res_b["planned_epochs"] < 50 and res_b["last_epoch"] == res_b["planned_epochs"]
