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
