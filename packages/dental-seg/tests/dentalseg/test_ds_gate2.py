"""Phase 1 gate, second round: CONV-02 criterion G-26 and the verified table, T-20 from several replicates
(G-27), main_v1's training split and published numbers (CONV-09, D-40), report-only leakage wording."""

import csv
import json

import pytest

from dentalseg import baselines as bl
from dentalseg import compare as cp
from dentalseg import conventions as cv
from dentalseg import handedness as hd
from dentalseg.bench import PUBLISHED, reproduce
from dentalseg.cli import main

NAN = float("nan")


# ------------------------------------------------------------------ CONV-02, criterion G-26
def _row(name, jaw, plus_quad, minus_quad, plus_central, minus_central, cues=True):
    """A measured scan: mean x of the quadrant / central incisor the table places on +x and on -x."""
    tab = cv.side_table()[jaw]
    r = {"name": name, "jaw": jaw, "front_checks_agree": int(cues), "occlusal_uncertain": 0, "occlusal_method": "normals",
         f"x_q{tab['+x']}": plus_quad, f"x_q{tab['-x']}": minus_quad,
         f"x_{10 * tab['+x'] + 1}": plus_central, f"x_{10 * tab['-x'] + 1}": minus_central}
    return r


def _good(k, jaw):
    return _row(f"G{k:07d}_{jaw}", jaw, 20.0, -20.0, 4.0, -4.0)


def _passing_set():
    return [_good(k, j) for k in range(50) for j in ("upper", "lower")]


def test_frame_failure_is_listed_not_counted():
    # both centrals on one side, 19-30 mm off the midline: the frame, not the table (the 10 scans of 3.11)
    bad = _row("F0000001_lower", "lower", -1.4, 17.5, 23.3, 26.4)
    s = hd.summarize(_passing_set() + [bad])
    lo = s["lower"]
    assert s["conv02_pass"] is True and lo["checked"] == 50 and not lo["disagree"]
    assert lo["unchecked_frame_midline_misses_centrals"] == ["F0000001_lower"]
    assert lo["cues_only"]["quadrants_disagree"] == ["F0000001_lower"]      # what the cue-only reading saw


def test_one_sided_central_is_a_frame_failure_too():
    near = _row("F0000002_upper", "upper", 20.0, -20.0, 6.0, 1.2)            # midline 1.2 mm inside a central
    s = hd.summarize(_passing_set() + [near])
    assert s["conv02_pass"] is True
    assert s["upper"]["unchecked_frame_midline_misses_centrals"] == ["F0000002_upper"]
    assert s["upper"]["cues_only"]["centrals_disagree"] == ["F0000002_upper"]


def test_the_frame_check_cannot_hide_a_mirror():
    # a wrong table (or a mirrored scan) still puts the centrals on opposite sides, only the other way round
    mirror = _row("M0000001_upper", "upper", -20.0, 20.0, -4.0, 4.0)
    s = hd.summarize(_passing_set() + [mirror])
    assert s["conv02_pass"] is False
    assert s["upper"]["disagree"] == ["M0000001_upper"] and s["upper"]["centrals_disagree"] == ["M0000001_upper"]
    assert not s["upper"]["unchecked_frame_midline_misses_centrals"]


def test_missing_central_and_disagreeing_cues_are_not_checked():
    rows = _passing_set() + [_row("C0000001_lower", "lower", 20.0, -20.0, 4.0, NAN),
                             _row("C0000002_lower", "lower", -20.0, 20.0, -4.0, 4.0, cues=False)]
    s = hd.summarize(rows)
    assert s["conv02_pass"] is True
    assert s["lower"]["unchecked_central_incisor_missing"] == ["C0000001_lower"]
    assert s["lower"]["unchecked_cues_disagree"] == 1


def test_fewer_than_50_checked_per_jaw_does_not_pass():
    rows = [_good(k, j) for k in range(49) for j in ("upper", "lower")]
    assert hd.summarize(rows)["conv02_pass"] is False


def test_summary_from_csv_equals_summary_in_memory(tmp_path):
    rows = _passing_set() + [_row("F0000001_lower", "lower", -1.4, 17.5, 23.3, 26.4),
                             _row("C0000001_upper", "upper", 20.0, -20.0, NAN, -4.0),
                             {"name": "E0000001_upper", "error": "scan not found"}]
    path = tmp_path / "handedness.csv"
    cols = []
    for r in rows:
        cols += [c for c in r if c not in cols]
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    a, b = hd.summarize(rows), hd.summarize(hd.read_rows(path))
    assert a == b and a["errors"] == ["E0000001_upper"]
    # the CLI judges an earlier measurement again without reading scans
    assert main(["verify-handedness", "--from-csv", str(path), "--out", str(tmp_path / "j")]) == 0
    assert json.loads((tmp_path / "j" / "handedness.json").read_text())["criterion"].startswith("G-26")
    with pytest.raises(SystemExit):
        main(["verify-handedness", "--out", str(tmp_path / "k")])


def test_table_is_verified_with_unchanged_content():
    tab = cv.side_table()
    assert tab["verified"] is True and tab["version"] == "conv-1"
    assert tab["upper"] == {"+x": 2, "-x": 1} and tab["lower"] == {"+x": 4, "-x": 3}


# ------------------------------------------------------------------ T-20 from several replicates (G-27)
def _proposal(margins: dict, valid=True, n=591, recipe=True):
    p = {"_failures": {"run1_only": [], "run2_only": [], "both": []}, "_recipe": {"valid": recipe},
         "_environment": {"same": True}}
    for m, v in margins.items():
        p[m] = {"proposed_margin": v if valid else None, "proposal_valid": valid, "n": n, "start_margin": None,
                "seed_to_seed_mean": -v / 3 if v else None, "ci": [-v, v / 2] if v else None}
    return p


def test_combine_takes_the_largest_valid_proposal():
    out = cp.combine_margins({"seed43": _proposal({"miou": 0.008, "boundary_assd_mm": 0.014}),
                              "seed44": _proposal({"miou": 0.006, "boundary_assd_mm": 0.019})})
    assert out["miou"]["margin"] == 0.008 and out["boundary_assd_mm"]["margin"] == 0.019
    assert out["miou"]["proposed"] == {"seed43": 0.008, "seed44": 0.006}


def test_combine_gives_no_margin_when_a_replicate_is_invalid_or_lists_differ():
    out = cp.combine_margins({"seed43": _proposal({"miou": 0.008}), "seed44": _proposal({"miou": 0.006}, valid=False)})
    assert out["miou"]["margin"] is None and out["miou"]["valid"] is False
    out = cp.combine_margins({"seed43": _proposal({"miou": 0.008}), "seed44": _proposal({"miou": 0.006}, n=590)})
    assert out["miou"]["margin"] is None


def test_combine_leaves_out_a_replicate_that_is_not_one():
    # seed 44 failed its recipe check: left out and listed; seed 45 (valid) is combined with seed 43
    bad = _proposal({"miou": 0.006}, valid=False, recipe=False)
    out = cp.combine_margins({"seed43": _proposal({"miou": 0.008}), "seed44": bad, "seed45": _proposal({"miou": 0.007})})
    assert out["miou"]["margin"] == 0.008 and out["_replicates"]["seed44"]["used"] is False
    assert "recipe" in out["_replicates"]["seed44"]["excluded_because"]
    # with only one valid replicate there is no margin at all
    out = cp.combine_margins({"seed43": _proposal({"miou": 0.008}), "seed44": bad})
    assert out["_enough_replicates"] is False and out["miou"]["margin"] is None


def test_cli_combine_margins(tmp_path):
    a, b = tmp_path / "margins_proposal_seed43.json", tmp_path / "margins_proposal_seed44.json"
    a.write_text(json.dumps(_proposal({"miou": 0.008})))
    b.write_text(json.dumps(_proposal({"miou": 0.009})))
    assert main(["combine-margins", str(a), str(b), "--out", str(tmp_path / "t20.json")]) == 0
    out = json.loads((tmp_path / "t20.json").read_text())
    assert out["miou"]["margin"] == 0.009 and sorted(out["_replicates"]) == ["seed43", "seed44"]
    b.write_text(json.dumps(_proposal({"miou": 0.009}, valid=False)))
    assert main(["combine-margins", str(a), str(b), "--out", str(tmp_path / "t20.json")]) == 2
    with pytest.raises(SystemExit):
        main(["combine-margins", str(a), "--out", str(tmp_path / "t20.json")])


# ------------------------------------------------------------------ main_v1 (CONV-09, D-40)
def _checkpoint(path, split_file, out_dir, epoch=19, best=0.8684120270469146):
    import torch

    torch.save({"model": {}, "meta": {}, "epoch": epoch, "best_metric": best,
                "config": {"data": {"split_file": str(split_file)}, "train": {"out_dir": str(out_dir), "seed": 42}}},
               path)


def _split(path, train, val, test):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"train": train, "val": val, "test": test}))


def _val_metrics(path, vals):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["epoch", "val_miou", "lr"])
        for i, v in enumerate(vals, 1):
            w.writerow([i, v, 1e-4])


def test_training_split_prefers_the_identified_original(tmp_path):
    pytest.importorskip("torch")  # the checkpoint is written with torch (optional extra `train`)
    orig = tmp_path / "main-run"
    ck = tmp_path / "main_v1.pt"
    _checkpoint(ck, "/workspace/main-run/split.json", "/workspace/main-run/train", epoch=1, best=0.86)
    _split(orig / "split.json", ["A_upper", "A_upper", "P1_lower"], ["B_upper"], ["C_upper", "P2_lower"])
    _val_metrics(orig / "train" / "metrics.csv", [0.80, 0.86, 0.85])
    _split(tmp_path / "rebuilt.json", ["A_upper", "A_upper", "P1_lower"], ["B_upper"], ["C_upper", "P2_lower"])
    # the first candidate is missing, the second (an extracted results archive of that run) is the run
    split, rep = bl.training_split(ck, rebuilt=tmp_path / "rebuilt.json", orig_runs=[tmp_path / "gone", orig],
                                   expect={"train": 3, "val": 1, "test": 2})
    assert rep["source"].startswith("original") and rep["rebuilt_same_as_original"] and rep["counts_match"]
    assert split["test"] == ["C_upper", "P2_lower"] and "no split.json" in rep["problems"][0]


def test_training_split_rebuilds_when_the_folder_is_another_run(tmp_path):
    pytest.importorskip("torch")  # the checkpoint is written with torch (optional extra `train`)
    orig = tmp_path / "main-run"
    ck = tmp_path / "main_v1.pt"
    _checkpoint(ck, "/workspace/main-run/split.json", "/workspace/main-run/train", epoch=1, best=0.86)
    _split(orig / "split.json", ["X_upper"], [], ["Y_upper"])
    _val_metrics(orig / "train" / "metrics.csv", [0.80, 0.84])              # not this checkpoint's run
    _split(tmp_path / "rebuilt.json", ["A_upper"], ["B_upper"], ["C_upper"])
    split, rep = bl.training_split(ck, rebuilt=tmp_path / "rebuilt.json", orig_runs=[orig],
                                   expect={"train": 2, "val": 1, "test": 1})
    assert rep["source"].startswith("rebuilt") and split["train"] == ["A_upper"]
    assert rep["counts_match"] is False and any("another run" in p for p in rep["problems"])
    # no folder at all: rebuilt, and the CLI writes the split with its check report
    out = tmp_path / "train_split.json"
    assert main(["training-split", "--checkpoint", str(ck), "--orig-run", str(tmp_path / "none"),
                 "--rebuilt", str(tmp_path / "rebuilt.json"), "--out", str(out)]) == 0
    chk = json.loads(out.with_suffix(".check.json").read_text())
    assert chk["source"].startswith("rebuilt") and "no split.json" in chk["problems"][0]
    # counts other than the recorded ones are a finding (exit 2), not silence
    assert main(["training-split", "--checkpoint", str(ck), "--orig-run", str(tmp_path / "none"),
                 "--rebuilt", str(tmp_path / "rebuilt.json"), "--expect", "2,1,1", "--out", str(out)]) == 2
    assert main(["training-split", "--checkpoint", str(ck), "--orig-run", str(tmp_path / "none"),
                 "--rebuilt", str(tmp_path / "rebuilt.json"), "--expect", "1,1,1", "--out", str(out)]) == 0


def test_published_numbers_of_both_baselines():
    assert {"teeth3ds_v1@t3d-test-591", "main_v1@t3d-test-591", "main_v1@pos-test-34"} <= set(PUBLISHED)
    s = {"miou": 0.7883, "tooth_identification": 0.9165, "boundary_assd_mm": 0.241, "boundary_hd95_mm": 2.08,
         "challenge_score": 0.9651, "n_failed": 0}
    s["n_listed"] = 34
    r = reproduce(s, "main_v1@pos-test-34")
    assert r["passed"] and r["_published"] == "main_v1@pos-test-34"
    assert not reproduce(dict(s, miou=0.785), "main_v1@pos-test-34")["passed"]      # 0.003 off: outside T-REPRO
    # the same numbers on a list of another size are not a reproduction
    r = reproduce(dict(s, n_listed=35), "main_v1@pos-test-34")
    assert not r["passed"] and r["_list"]["same_size"] is False


def test_t_repro_allows_the_rounding_of_the_published_three_decimals():
    """Audit P3-02: T-REPRO as the code applies it (docs/thresholds.md) - tolerance + 0.0005, the rounding of the
    three published decimals: mIoU within 0.0025, TIA within 0.0035 of the published value."""
    s = {"miou": 0.788, "tooth_identification": 0.917, "boundary_assd_mm": 0.24, "boundary_hd95_mm": 2.1,
         "challenge_score": 0.965, "n_failed": 0, "n_listed": 34}
    key = "main_v1@pos-test-34"                                    # published: mIoU 0.788, TIA 0.917
    assert reproduce(s, key)["passed"]
    assert reproduce(dict(s, miou=0.788 + 0.0024), key)["passed"]
    assert not reproduce(dict(s, miou=0.788 + 0.0026), key)["passed"]
    assert reproduce(dict(s, miou=0.788 - 0.0024), key)["passed"]
    assert not reproduce(dict(s, miou=0.788 - 0.0026), key)["passed"]
    assert reproduce(dict(s, tooth_identification=0.917 + 0.0034), key)["passed"]
    assert not reproduce(dict(s, tooth_identification=0.917 + 0.0036), key)["passed"]
    assert reproduce(dict(s, boundary_hd95_mm=9.9), key)["passed"]          # reported, not gated


def test_report_only_leakage_is_not_worded_as_a_stop(tmp_path, capsys):
    sp = tmp_path / "split.json"
    sp.write_text(json.dumps({"train": ["P0000001_upper"], "test": ["P0000001_lower"]}))
    assert main(["check-leakage", "--split", str(sp), "--subsets", "train,test", "--report-only"]) == 2
    out = capsys.readouterr().out
    assert "reported - no job uses this split" in out and "must not start" not in out
    assert main(["check-leakage", "--split", str(sp), "--subsets", "train,test"]) == 2
    assert "must not start" in capsys.readouterr().out


def test_check_leakage_extends_a_seed_index_and_fails_closed(tmp_path):
    import numpy as np

    from alignerseg.fdi import class_to_fdi
    from alignerseg.io import save_ply
    from alignerseg.synth import generate_jaw
    from dentalseg.leakage import read_index

    rng = np.random.default_rng(11)
    for root, n in ((tmp_path / "t3d", "AAAA0000_lower"), (tmp_path / "t3d", "BBBB0000_lower"),
                    (tmp_path / "p3d", "000031_lower")):
        V, F, cls, _ = generate_jaw("lower", rng, spacing=0.9)
        save_ply(root / n / f"{n}.ply", V, F)
    idx = tmp_path / "index.csv"
    sp = tmp_path / "split.json"
    sp.write_text(json.dumps({"train": ["AAAA0000_lower"], "test": ["BBBB0000_lower"]}))
    assert main(["check-leakage", "--split", str(sp), "--subsets", "train,test", "--data-root", str(tmp_path / "t3d"),
                 "--index", str(idx)]) == 0
    assert sorted(read_index(idx)) == ["AAAA0000_lower", "BBBB0000_lower"]
    # a larger split seeded with that index: only the new scan is fingerprinted, the index grows
    sp.write_text(json.dumps({"train": ["AAAA0000_lower", "000031_lower"], "test": ["BBBB0000_lower"]}))
    assert main(["check-leakage", "--split", str(sp), "--subsets", "train,test", "--data-root", str(tmp_path / "t3d"),
                 "--data-root", str(tmp_path / "p3d"), "--index", str(idx)]) == 0
    assert sorted(read_index(idx)) == ["000031_lower", "AAAA0000_lower", "BBBB0000_lower"]
    # a scan found nowhere: the content check would skip it, so the check fails instead
    sp.write_text(json.dumps({"train": ["AAAA0000_lower", "CCCC0000_lower"], "test": ["BBBB0000_lower"]}))
    assert main(["check-leakage", "--split", str(sp), "--subsets", "train,test", "--data-root", str(tmp_path / "t3d"),
                 "--index", str(idx)]) == 2
