"""nnU-Net v2 trainers for dental CBCT.

This module is self-contained (it imports only nnunetv2 and torch) because ``dentalct
install-trainers`` copies it into nnU-Net's trainer folder, where nnU-Net finds trainers by class
name for training *and* inference.

* ``nnUNetTrainer_DentalNoLR`` - no mirroring along the patient left-right axis, neither as
  augmentation nor as test-time augmentation.  Left/right decides FDI quadrants and canal/sinus
  sides; the ToothFairy2 winners found this the single most important change.  Volumes must be in
  LPS orientation (``dentalct`` export guarantees it), so the left-right axis is array axis 2.
  Also: optional time budget (the epoch count is fitted to the budget after a few epochs and the
  learning-rate schedule follows), optional wall-clock stop for one session, and no full final
  validation for fold "all" (it would re-predict every training case).
* ``nnUNetTrainer_DentalNoLR_FT`` - fine-tuning from a previous model, all weights including the
  output layers, lower learning rate, 300 epochs by default.

Environment variables:
  DENTALCT_MAX_EPOCHS        epochs (default 1000, fine-tuning 300)
  DENTALCT_TIME_BUDGET_H     total training hours; 0 = no budget
  DENTALCT_SESSION_HOURS     stop this session after N hours, resumable with --c
  DENTALCT_ITERS_PER_EPOCH   iterations per epoch (smoke tests)
  DENTALCT_VAL_ITERS         validation iterations per epoch (smoke tests)
  DENTALCT_FINAL_VALIDATION  1 = run nnU-Net's full validation even for fold "all"
  DENTALCT_INIT_CHECKPOINT   fine-tuning: checkpoint to start from
  DENTALCT_FT_LR             fine-tuning: initial learning rate (default 1e-3)

The trainer runs inside nnU-Net and reads no ``configs/thresholds.yaml``: its own numbers (epochs, learning rate of
fine-tuning, the epochs timed before a budget fits the epoch count, the share of tensors a fine-tuning start must
match) are written with the run, in ``dentalct_state.json`` of the fold, and ``dentalct export-model`` copies them into
the model's ``model.json`` (``training``) - the record of the run's configuration (dental-ct audit of 17.11.2026, P1-11).
"""

import json
import os
import time
from os.path import isfile, join

import numpy as np
import torch
from nnunetv2.training.nnUNetTrainer.nnUNetTrainer import nnUNetTrainer

LR_ARRAY_AXIS = 2  # x axis of SimpleITK (z, y, x) arrays of LPS volumes = patient right -> left
STATE_FILE = "dentalct_state.json"
BUDGET_EPOCHS_TIMED = 6       # epochs timed before a time budget fits the epoch count
FT_EPOCHS, FT_LR = 300, 1e-3  # fine-tuning's defaults (DENTALCT_MAX_EPOCHS, DENTALCT_FT_LR override them)
INIT_MATCH_MIN = 0.9          # the share of the network's tensors a fine-tuning start must match


def lr_axis(transpose_forward, dim: int, lr_array_axis: int = LR_ARRAY_AXIS):
    """The patient's left-right axis in nnU-Net's data: nnU-Net moves original array axis ``transpose_forward[i]`` to
    axis ``i``, so the left-right axis lands where ``lr_array_axis`` stands in ``transpose_forward``; a 2D configuration
    sees the last two axes only (minus one), and None when it slices along the left-right axis.  Torch-free, so that
    tests/test_nnunet_axes.py checks it for every permutation without nnU-Net (dental-ct audit 17.11.2026, P2-01)."""
    ax = list(transpose_forward).index(lr_array_axis)
    if dim == 2:  # numeric: a 2D configuration
        ax -= 1          # 2D configurations see the last two axes only
    return ax if ax >= 0 else None


def _env_int(name, default):
    v = os.environ.get(name, "")
    return int(v) if v.strip() else default


def _env_float(name, default):
    v = os.environ.get(name, "")
    return float(v) if v.strip() else default


class nnUNetTrainer_DentalNoLR(nnUNetTrainer):
    default_epochs = 1000

    def __init__(self, plans: dict, configuration: str, fold: int, dataset_json: dict,
                 device: torch.device = torch.device("cuda")):
        super().__init__(plans, configuration, fold, dataset_json, device)
        self.num_epochs = _env_int("DENTALCT_MAX_EPOCHS", self.default_epochs)
        it = _env_int("DENTALCT_ITERS_PER_EPOCH", 0)
        if it > 0:
            self.num_iterations_per_epoch = it
        vit = _env_int("DENTALCT_VAL_ITERS", 0)
        if vit > 0:
            self.num_val_iterations_per_epoch = vit
        self.dentalct_budget_s = _env_float("DENTALCT_TIME_BUDGET_H", 0.0) * 3600.0  # numeric: hours -> seconds
        self.dentalct_session_s = _env_float("DENTALCT_SESSION_HOURS", 0.0) * 3600.0  # numeric: hours -> seconds
        self.dentalct_state = {"elapsed_s": 0.0, "planned_epochs": None, "epoch_times": [],
                               "settings": self.dentalct_settings()}

    def dentalct_settings(self) -> dict:
        """The run's own numbers, for model.json (P1-11): this trainer reads no configs/thresholds.yaml."""
        return {"trainer": type(self).__name__, "num_epochs": int(self.num_epochs),
                "initial_lr": float(self.initial_lr), "budget_h": _env_float("DENTALCT_TIME_BUDGET_H", 0.0),
                "budget_epochs_timed": BUDGET_EPOCHS_TIMED, "init_match_min": INIT_MATCH_MIN,
                "init_checkpoint": bool(os.environ.get("DENTALCT_INIT_CHECKPOINT", ""))}

    # ---------------------------------------------------------------- mirroring
    def dentalct_lr_axis(self, dim: int):
        return lr_axis(self.plans_manager.transpose_forward, dim)

    def configure_rotation_dummyDA_mirroring_and_inital_patch_size(self):
        rot, dummy_2d, initial_ps, mirror_axes = \
            super().configure_rotation_dummyDA_mirroring_and_inital_patch_size()
        dim = len(self.configuration_manager.patch_size)
        lr = self.dentalct_lr_axis(dim)
        axes = tuple(a for a in (mirror_axes or ()) if a != lr) or None
        self.inference_allowed_mirroring_axes = axes
        self.print_to_log_file(f"dentalct: mirroring allowed on axes {axes}, "
                               f"left-right axis {lr} excluded")
        return rot, dummy_2d, initial_ps, axes

    # ---------------------------------------------------------------- budget
    def _state_path(self):
        return join(self.output_folder, STATE_FILE)

    def _load_state(self):
        if self.current_epoch > 0 and isfile(self._state_path()):
            now = self.dentalct_state["settings"]
            with open(self._state_path()) as fh:
                self.dentalct_state.update(json.load(fh))
            # the record keeps the first session's settings and adds a resumed session's where they differ from the
            # ones in force - the last change, else the first: a budget or a learning rate changed between sessions is
            # part of how the model was trained (review of stage 6 of the dental-ct audit of 17.11.2026, M3 - the first
            # session's overwrote them unseen; its recheck, N4 - a return to the first settings went unrecorded)
            changes = self.dentalct_state.get("settings_on_resume") or []
            in_force = {k: v for k, v in changes[-1].items() if k != "from_epoch"} if changes else \
                self.dentalct_state.get("settings")
            if in_force != now:
                self.dentalct_state.setdefault("settings_on_resume", []).append(
                    {"from_epoch": int(self.current_epoch), **now})
            planned = self.dentalct_state.get("planned_epochs")
            if planned:
                self.num_epochs = min(self.num_epochs, int(planned))
                self.lr_scheduler.max_steps = self.num_epochs

    def _save_state(self):
        if self.local_rank == 0:
            os.makedirs(self.output_folder, exist_ok=True)
            with open(self._state_path(), "w") as fh:
                json.dump(self.dentalct_state, fh)

    def _after_epoch(self, seconds: float, session_start: float) -> bool:
        """Book-keeping after an epoch; returns False when this session should stop."""
        st = self.dentalct_state
        st["elapsed_s"] += seconds
        st["epoch_times"] = (st["epoch_times"] + [round(seconds, 2)])[-50:]  # numeric: record length
        if self.dentalct_budget_s > 0 and st["planned_epochs"] is None and \
                len(st["epoch_times"]) >= BUDGET_EPOCHS_TIMED:
            t_epoch = float(np.median(st["epoch_times"][1:]))
            remaining = max(0.0, self.dentalct_budget_s - st["elapsed_s"])
            planned = int(min(self.num_epochs, self.current_epoch + max(1, int(remaining // t_epoch))))
            st["planned_epochs"] = planned
            if planned < self.num_epochs:
                self.num_epochs = planned
                self.lr_scheduler.max_steps = planned
            self.print_to_log_file(
                f"dentalct: {t_epoch:.1f} s per epoch, budget {self.dentalct_budget_s / 3600:.1f} h "  # numeric: unit
                f"-> {self.num_epochs} epochs in total")
        self._save_state()
        if self.dentalct_session_s > 0 and time.time() - session_start > self.dentalct_session_s:
            if self.current_epoch < self.num_epochs:
                self.save_checkpoint(join(self.output_folder, "checkpoint_latest.pth"))
                self.print_to_log_file("dentalct: session time is up; checkpoint saved, resume with --c")
                return False
        return True

    def run_training(self):
        session_start = time.time()
        self.on_train_start()
        self._load_state()
        while self.current_epoch < self.num_epochs:
            t0 = time.time()
            self.on_epoch_start()
            self.on_train_epoch_start()
            train_outputs = []
            for _ in range(self.num_iterations_per_epoch):
                train_outputs.append(self.train_step(next(self.dataloader_train)))
            self.on_train_epoch_end(train_outputs)
            with torch.no_grad():
                self.on_validation_epoch_start()
                val_outputs = []
                for _ in range(self.num_val_iterations_per_epoch):
                    val_outputs.append(self.validation_step(next(self.dataloader_val)))
                self.on_validation_epoch_end(val_outputs)
            self.on_epoch_end()
            if not self._after_epoch(time.time() - t0, session_start):
                self._stop_dataloaders()
                raise SystemExit(0)
        self.on_train_end()

    def _stop_dataloaders(self):
        for dl in (getattr(self, "dataloader_train", None), getattr(self, "dataloader_val", None)):
            if dl is not None and hasattr(dl, "_finish"):
                try:
                    dl._finish()
                except Exception:
                    pass

    def perform_actual_validation(self, save_probabilities: bool = False):
        if self.fold == "all" and os.environ.get("DENTALCT_FINAL_VALIDATION", "0") != "1":
            self.print_to_log_file("dentalct: fold 'all' - full validation skipped "
                                   "(set DENTALCT_FINAL_VALIDATION=1 to run it)")
            return
        return super().perform_actual_validation(save_probabilities)


class nnUNetTrainer_DentalNoLR_FT(nnUNetTrainer_DentalNoLR):
    default_epochs = FT_EPOCHS

    def __init__(self, plans: dict, configuration: str, fold: int, dataset_json: dict,
                 device: torch.device = torch.device("cuda")):
        super().__init__(plans, configuration, fold, dataset_json, device)
        self.initial_lr = _env_float("DENTALCT_FT_LR", FT_LR)
        self.dentalct_state["settings"] = self.dentalct_settings()

    def on_train_start(self):
        super().on_train_start()
        if self.current_epoch == 0:
            self._load_init_weights()

    def _load_init_weights(self):
        path = os.environ.get("DENTALCT_INIT_CHECKPOINT", "")
        if not path:
            raise RuntimeError("DENTALCT_INIT_CHECKPOINT is not set: fine-tuning needs a starting model")
        ckpt = torch.load(path, map_location=self.device, weights_only=False)
        src = ckpt["network_weights"]
        mod = self.network.module if self.is_ddp else self.network
        mod = getattr(mod, "_orig_mod", mod)
        dst = mod.state_dict()
        loaded, skipped = 0, []
        for k, v in dst.items():
            sk = k if k in src else ("module." + k if "module." + k in src else None)
            if sk is not None and src[sk].shape == v.shape:
                dst[k] = src[sk]
                loaded += 1
            else:
                skipped.append(k)
        if loaded < INIT_MATCH_MIN * len(dst):
            raise RuntimeError(f"only {loaded}/{len(dst)} tensors match {path}: different network? "
                               "Fine-tuning needs the plans of the starting model "
                               "(nnUNetv2_move_plans_between_datasets).")
        mod.load_state_dict(dst)
        self.print_to_log_file(f"dentalct: initialised {loaded}/{len(dst)} tensors from {path}; "
                               f"not matched: {skipped[:10]}")  # numeric: the first ones only, in a log line (format)
