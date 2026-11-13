"""Audit P1-04: what a pod run produced is sealed on the pod - sha256 lines and registry entries for its models."""
import hashlib
from importlib.util import find_spec

import pytest
import yaml

from dentalseg.podseal import NOT_RECORDED, find_models, registry_entries, registry_yaml, sha256sums


def _write(path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_sha256_lines_are_what_sha256sum_writes(tmp_path):
    a = _write(tmp_path / "run" / "a.zip", b"first")
    b = _write(tmp_path / "run" / "sub" / "b.pt", b"second")
    text = sha256sums([a, b])
    assert text == (f"{hashlib.sha256(b'first').hexdigest()}  a.zip\n"
                    f"{hashlib.sha256(b'second').hexdigest()}  b.pt\n")
    assert sha256sums([b], base=tmp_path / "run").endswith("  sub/b.pt\n")       # paths inside the models archive


def test_registry_entries_take_only_what_the_metadata_says(tmp_path):
    run = tmp_path / "run"
    with_note = _write(run / "cand_c" / "model.pt", b"weights c")
    without = _write(run / "pilot-x" / "model.pt", b"weights x")
    _write(run / "notes.txt", b"not a model")
    assert find_models(run) == [with_note, without]
    metas = {with_note: {"licence_note": "Teeth3DS+ only\n(permission)", "_epoch": 7, "_best_metric": 0.91},
             without: {}}
    entries = registry_entries(find_models(run), "phase2_run9", run, "models_phase2_run9.zip",
                               meta_reader=lambda p: metas[p])
    c, x = entries
    assert c["id"] == "dental-seg/phase2_run9_cand_c_model" and x["id"] == "dental-seg/phase2_run9_pilot_x_model"
    assert c["sha256"] == hashlib.sha256(b"weights c").hexdigest() and c["bytes"] == len(b"weights c")
    assert c["licence_note"] == "Teeth3DS+ only (permission)"
    assert "best epoch 7" in c["trained_on"] and "0.91" in c["trained_on"]
    assert c["lives_at"] == ["models_phase2_run9.zip:models_phase2_run9/cand_c/model.pt"]
    assert x["licence_note"] == NOT_RECORDED and x["trained_on"] == NOT_RECORDED   # never invented
    assert "role is written when" in c["role"]
    loaded = yaml.safe_load(registry_yaml(entries, "phase2_run9"))
    assert [e["sha256"] for e in loaded] == [c["sha256"], x["sha256"]]


def test_entries_have_the_fields_of_the_registry(tmp_path):
    run = tmp_path / "run"
    model = _write(run / "m" / "model.pt", b"w")
    (entry,) = registry_entries([model], "r", run, "models_r.zip", meta_reader=lambda p: {"licence_note": "n"})
    registry = yaml.safe_load(open(_registry_path()))["models"]
    assert set(entry) == set(registry[0])                                   # teeth3ds_v1's entry


def test_a_run_without_models_says_so(tmp_path):
    assert "no model files" in registry_yaml([], "phase2_run5")
    assert sha256sums([]) == ""


@pytest.mark.skipif(find_spec("torch") is None, reason="needs torch")
def test_register_models_on_a_run_folder(tmp_path, capsys):
    import torch

    from dentalseg.cli import main

    run = tmp_path / "run"
    (run / "cand_c").mkdir(parents=True)
    torch.save({"model": {}, "meta": {"licence_note": "synthetic test data"}, "epoch": 3, "best_metric": 0.5},
               run / "cand_c" / "cand_c.pt")
    assert main(["register-models", str(run), "--run", "demo_run"]) == 0
    reg = yaml.safe_load((run / "registry_demo_run.yaml").read_text())
    assert reg[0]["licence_note"] == "synthetic test data" and "best epoch 3" in reg[0]["trained_on"]
    sums = (run / "SHA256SUMS_models.txt").read_text()
    assert sums == f"{reg[0]['sha256']}  cand_c/cand_c.pt\n"
    torch.save({"model": {}, "meta": {}}, run / "cand_c" / "second.pt")               # no licence note: a finding
    assert main(["register-models", str(run), "--run", "demo_run"]) == 2
    assert "no licence note" in capsys.readouterr().out


def _registry_path():
    from pathlib import Path

    root = Path(__file__).resolve().parents[4] / "models" / "registry.yaml"      # monorepo root; absent on pods
    if not root.exists():
        pytest.skip("models/registry.yaml is in the monorepo root, not on pods")
    return root
