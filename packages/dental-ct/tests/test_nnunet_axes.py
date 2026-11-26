"""The left-right axis our trainer keeps out of mirroring, for every axis order nnU-Net may choose (dental-ct audit of
17.11.2026, P2-01): the slow dry run sees only the identity order, where a broken lookup ("tf.index(2)" replaced by
"2") gives the same answer.  The function is read out of trainers.py without importing it (that module needs torch
and nnU-Net, and is copied into nnU-Net's own folder, so it cannot import dentalct)."""
from __future__ import annotations

import ast
import itertools
from pathlib import Path

import pytest

TRAINERS = Path(__file__).resolve().parents[1] / "src" / "dentalct" / "nnunet" / "trainers.py"


def _from_trainers():
    tree = ast.parse(TRAINERS.read_text(encoding="utf-8"))
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "lr_axis") or
            (isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "LR_ARRAY_AXIS" for t in n.targets))]
    ns: dict = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(TRAINERS), "exec"), ns)
    return ns["lr_axis"], ns["LR_ARRAY_AXIS"]


@pytest.mark.parametrize("order", list(itertools.permutations((0, 1, 2))))
def test_the_left_right_axis_follows_nnunet_s_axis_order(order):
    lr_axis, LR = _from_trainers()
    assert LR == 2                                        # x of a (z, y, x) array of an LPS volume
    assert lr_axis(order, 3) == list(order).index(2)
    two_d = list(order).index(2) - 1                      # a 2D configuration sees the last two axes
    assert lr_axis(order, 2) == (two_d if two_d >= 0 else None)


def test_the_named_orders():
    lr_axis, _ = _from_trainers()
    assert lr_axis([0, 1, 2], 3) == 2 and lr_axis([1, 0, 2], 3) == 2 and lr_axis([2, 0, 1], 3) == 0
    assert lr_axis([1, 2, 0], 3) == 1 and lr_axis([0, 1, 2], 2) == 1 and lr_axis([2, 0, 1], 2) is None


def _trainer_with_stub_parent():
    """The trainer's two mirroring methods, read out of trainers.py, on a stand-in for nnU-Net's trainer: the parent
    returns what nnU-Net would (rotation, dummy 2D, patch size, mirror axes)."""
    tree = ast.parse(TRAINERS.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "nnUNetTrainer_DentalNoLR")
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef)
               and n.name in ("dentalct_lr_axis", "configure_rotation_dummyDA_mirroring_and_inital_patch_size")]
    assert len(methods) == 2
    stub = ast.ClassDef(name="Trainer", bases=[ast.Name(id="Parent", ctx=ast.Load())], keywords=[], body=methods,
                        decorator_list=[], type_params=[])
    lr_axis, _ = _from_trainers()

    class Parent:
        def __init__(self, order, patch, mirror):
            self.plans_manager = type("P", (), {"transpose_forward": order})()
            self.configuration_manager = type("C", (), {"patch_size": patch})()
            self._mirror, self.logged = mirror, []

        def configure_rotation_dummyDA_mirroring_and_inital_patch_size(self):
            return "rot", False, (64,) * len(self.configuration_manager.patch_size), self._mirror

        def print_to_log_file(self, *a):
            self.logged.append(" ".join(str(x) for x in a))

    ns = {"Parent": Parent, "lr_axis": lr_axis}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[stub], type_ignores=[])), str(TRAINERS), "exec"), ns)
    return ns["Trainer"]


@pytest.mark.parametrize("order", list(itertools.permutations((0, 1, 2))))
def test_the_trainer_keeps_the_left_right_axis_out_of_training_and_inference_mirroring(order):
    """Review of stage 5, T4: the trainer's own code - augmentation and test-time mirroring both lose that axis."""
    T = _trainer_with_stub_parent()
    t = T(order, (128, 128, 128), (0, 1, 2))
    rot, dummy, ps, axes = t.configure_rotation_dummyDA_mirroring_and_inital_patch_size()
    lr = list(order).index(2)
    assert axes == tuple(a for a in (0, 1, 2) if a != lr) and t.inference_allowed_mirroring_axes == axes
    assert (rot, dummy, ps) == ("rot", False, (64, 64, 64)) and f"left-right axis {lr} excluded" in t.logged[0]
    t2 = T(order, (128, 128), (0, 1))                       # 2D: the last two axes only
    two_d = lr - 1
    _, _, _, axes2 = t2.configure_rotation_dummyDA_mirroring_and_inital_patch_size()
    assert axes2 == (tuple(a for a in (0, 1) if a != two_d) or None) and t2.inference_allowed_mirroring_axes == axes2


def test_a_resumed_session_keeps_the_first_settings_and_adds_its_own(tmp_path):
    """Review of stage 6, M3: the trainer's record of its settings (model.json's ``training``) - a resumed session
    whose settings differ (another budget) adds them, from its epoch on, and never overwrites the first session's;
    a session with the settings in force adds nothing.  Its recheck, N4: a later session back on the first settings
    adds them again (the record suggested the changed ones ran to the end), and model.json keeps the record (M3o1)."""
    import json
    import os

    tree = ast.parse(TRAINERS.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "nnUNetTrainer_DentalNoLR")
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in ("_state_path", "_load_state")]
    state_file = next(n.value.value for n in tree.body if isinstance(n, ast.Assign)
                      and any(getattr(t, "id", None) == "STATE_FILE" for t in n.targets))
    stub = ast.ClassDef(name="Trainer", bases=[], keywords=[], body=methods, decorator_list=[], type_params=[])
    ns = {"json": json, "isfile": os.path.isfile, "join": os.path.join, "STATE_FILE": state_file}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[stub], type_ignores=[])), str(TRAINERS), "exec"), ns)

    def trainer(settings, epoch):
        t = ns["Trainer"]()
        t.output_folder, t.current_epoch, t.num_epochs = str(tmp_path), epoch, 1000
        t.lr_scheduler = type("S", (), {"max_steps": 1000})()
        t.dentalct_state = {"elapsed_s": 0.0, "planned_epochs": None, "epoch_times": [], "settings": settings}
        return t

    first, later = {"budget_h": 36.0, "initial_lr": 0.01}, {"budget_h": 12.0, "initial_lr": 0.01}
    (tmp_path / state_file).write_text(json.dumps({"elapsed_s": 5.0, "planned_epochs": 300, "epoch_times": [1.0],
                                                   "settings": first}), encoding="utf-8")
    t = trainer(later, 40)
    t._load_state()
    assert t.dentalct_state["settings"] == first and t.num_epochs == 300
    assert t.dentalct_state["settings_on_resume"] == [{"from_epoch": 40, **later}]
    same = trainer(dict(first), 40)
    same._load_state()
    assert "settings_on_resume" not in same.dentalct_state
    (tmp_path / state_file).write_text(json.dumps(t.dentalct_state), encoding="utf-8")
    back = trainer(dict(first), 80)
    back._load_state()
    assert back.dentalct_state["settings_on_resume"] == [{"from_epoch": 40, **later}, {"from_epoch": 80, **first}]
    again = trainer(dict(first), 120)                       # the settings in force are the first again: nothing new
    (tmp_path / state_file).write_text(json.dumps(back.dentalct_state), encoding="utf-8")
    again._load_state()
    assert again.dentalct_state["settings_on_resume"] == back.dentalct_state["settings_on_resume"]
    from dentalct.nnunet.model import training_record

    assert training_record(back.dentalct_state) == {**first, "planned_epochs": 300,
                                                    "settings_on_resume": back.dentalct_state["settings_on_resume"]}
    assert training_record(same.dentalct_state) == {**first, "planned_epochs": 300}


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
    assert meta["training"]["0"]["settings_on_resume"] == state["settings_on_resume"] and "elapsed_s" not in \
        meta["training"]["0"]
