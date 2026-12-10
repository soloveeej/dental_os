"""Round 2 of stage 6, after the first suite run: model.json's training record through export_model (torch), and the
floor's label in check-config's warnings.  usage: patch_after_suite.py <package dir>"""
import sys
from pathlib import Path

PKG = Path(sys.argv[1])


def patch(rel, pairs):
    p = PKG / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


s = (PKG / "tests/test_nnunet_axes.py").read_text(encoding="utf-8")
assert "def test_model_json_keeps" not in s
(PKG / "tests/test_nnunet_axes.py").write_text(s.rstrip("\n") + '''


def test_model_json_keeps_the_trainer_s_record_of_each_fold(tmp_path):
    """Recheck of stage 6, N4 (its mutant M3o1): the exported model's model.json holds each fold's training record -
    the first session's settings, the planned epochs and the resumed sessions' changes - as the trainer wrote them.
    The export reads the checkpoints with torch: without it the test is skipped."""
    torch = pytest.importorskip("torch")
    import json
    import zipfile

    from dentalct.nnunet.model import export_model, training_record

    d = tmp_path / "Dataset990_probe" / "nnUNetTrainer_DentalNoLR__nnUNetPlans__3d_fullres"
    (d / "fold_0").mkdir(parents=True)
    for name in ("plans.json", "dataset.json"):
        (d / name).write_text("{}", encoding="utf-8")
    torch.save({"network_weights": {"w": torch.zeros(2)}, "current_epoch": 120}, d / "fold_0" / "checkpoint_final.pth")
    state = {"settings": {"budget_h": 36.0}, "planned_epochs": 300, "elapsed_s": 5.0,
             "settings_on_resume": [{"from_epoch": 40, "budget_h": 12.0}, {"from_epoch": 80, "budget_h": 36.0}]}
    (d / "fold_0" / "dentalct_state.json").write_text(json.dumps(state), encoding="utf-8")
    with zipfile.ZipFile(export_model(tmp_path / "Dataset990_probe", tmp_path / "model.zip")) as z:
        meta = json.loads(z.read("model/model.json"))
    assert meta["training"] == {"0": training_record(state)}
    assert meta["training"]["0"]["settings_on_resume"] == state["settings_on_resume"] and "elapsed_s" not in \\
        meta["training"]["0"]
''', encoding="utf-8")
patch("tests/test_audit_17_11_verdicts.py", [(
    '''    named = {n for n in BELOW_FLOOR if any(f"'{n}' = " in w and "resolution floor" in w for w in warnings)}
    assert named == BELOW_FLOOR
''', '''    named = {n for n in BELOW_FLOOR if any(f"'{n}' = " in w and "resolution floor" in w for w in warnings)}
    assert named == BELOW_FLOOR
    # the floor says where it comes from: floor_mm or the device's measured resolution, the larger (recheck N5)
    assert all("the larger of floor_mm and device_phantom_mm" in w for w in warnings if "resolution floor" in w)
''')])
print("ok")
