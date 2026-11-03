from __future__ import annotations

import torch
import torch.nn.functional as F

from .fdi import IGNORE


def segmentation_loss(logits: torch.Tensor, y: torch.Tensor, num_classes: int,
                      dice_weight: float = 1.0, class_weights: torch.Tensor | None = None):
    """Cross-entropy + soft Dice over the classes present in the batch."""
    logits = logits.float()
    ce = F.cross_entropy(logits, y, weight=class_weights, ignore_index=IGNORE)
    valid = y != IGNORE
    if dice_weight > 0 and valid.any():
        p = logits[valid].softmax(-1)
        t = F.one_hot(y[valid], num_classes).float()
        inter = (p * t).sum(0)
        denom = p.sum(0) + t.sum(0)
        dice = (2 * inter + 1.0) / (denom + 1.0)
        present = t.sum(0) > 0
        dice_loss = 1.0 - dice[present].mean()
    else:
        dice_loss = torch.zeros((), device=logits.device)
    total = ce + dice_weight * dice_loss
    return total, {"ce": float(ce.detach()), "dice": float(dice_loss.detach())}
