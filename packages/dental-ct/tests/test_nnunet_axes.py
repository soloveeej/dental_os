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


def test_the_trainer_uses_it_and_keeps_that_axis_out_of_mirroring():
    src = TRAINERS.read_text(encoding="utf-8")
    assert "return lr_axis(self.plans_manager.transpose_forward, dim)" in src
    assert "lr = self.dentalct_lr_axis(dim)" in src and "axes = tuple(a for a in (mirror_axes or ()) if a != lr)" in src
