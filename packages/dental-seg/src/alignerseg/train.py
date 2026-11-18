"""Training loop with per-epoch checkpoints, resume and CSV (+ optional W&B) logging."""

from __future__ import annotations

import csv
import json
import math
import os
import random
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

from . import __version__
from .config import save_config
from .dataset import AugmentConfig, FeatureConfig, PreparedScans
from .fdi import NUM_CLASSES
from .losses import segmentation_loss
from .metrics import accuracy, miou
from .models import build_model, model_io


def pick_device(name: str = "auto") -> torch.device:
    if name == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(name)


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def resolve_files(cfg: dict, subsets: list[str]) -> list[Path]:
    available = {}
    for d in cfg["data"]["processed_dirs"]:
        for p in Path(d).glob("*.npz"):
            available[p.stem] = p
    split_file = cfg["data"].get("split_file")
    if not split_file:
        return sorted(available.values()) if "train" in subsets else []
    with open(split_file) as fh:
        split = json.load(fh)
    names = [n for s in subsets for n in split.get(s, [])]
    missing = [n for n in names if n not in available]
    if missing:
        print(f"[warn] {len(missing)} scans from {subsets} not found in processed_dirs "
              f"(first: {missing[:3]})")
    return [available[n] for n in names if n in available]


def n_classes(cfg: dict) -> int:
    """Classes of the model: the 17 positional classes unless the model section says otherwise (a crop
    refiner of dental-seg candidate A has 2)."""
    return int(cfg["model"].get("num_classes", NUM_CLASSES))


def model_meta(cfg: dict) -> dict:
    return {"num_classes": n_classes(cfg), "features": cfg["features"], "model": cfg["model"],
            "target_faces": cfg["data"]["target_faces"], "version": __version__,
            "class_scheme": "canonical-side positional classes, see alignerseg/fdi.py"}


def load_model_from_checkpoint(path, device="cpu"):
    # weights_only: a model file that comes from another machine must not be able to run code
    ckpt = torch.load(path, map_location=device, weights_only=True)
    meta = ckpt["meta"]
    model = build_model(meta["model"]["name"], **{k: v for k, v in meta["model"].items() if k not in ("name", "num_classes")},
                        num_classes=meta["num_classes"])
    model.load_state_dict(ckpt["model"])
    model.to(device).eval()
    return model, meta, ckpt


def _grad_scaler():
    try:
        return torch.amp.GradScaler("cuda")
    except (AttributeError, TypeError):  # torch < 2.3
        return torch.cuda.amp.GradScaler()


def _amp_settings(device: torch.device, amp: str):
    if device.type != "cuda" or amp in (None, "none", False):
        return False, None, None
    if amp == "bf16" and torch.cuda.is_bf16_supported():
        return True, torch.bfloat16, None
    return True, torch.float16, _grad_scaler()


def export_model(checkpoint, out_path, licence_note: str | None = None) -> dict:
    """Weights + metadata only (no optimizer state): what inference needs, ~3x smaller.
    ``licence_note``: the dataset manifest with licences and permissions (NFR-05), stored as
    ``meta["licence_note"]``; dental-seg copies it into the provenance of every document."""
    ck = torch.load(checkpoint, map_location="cpu", weights_only=True)      # brief §7: never unpickle code (P3-03)
    slim = {k: ck[k] for k in ("model", "meta", "config", "epoch", "best_metric") if k in ck}
    if licence_note:
        slim["meta"] = dict(slim.get("meta") or {}, licence_note=str(licence_note)[:1000])
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    torch.save(slim, out_path)
    return {"epoch": int(ck.get("epoch", -1)) + 1, "best_metric": float(ck.get("best_metric", float("nan")))}


@torch.no_grad()
def validate(model, loader, device, amp_on=False, amp_dtype=None, io=None, num_classes: int = NUM_CLASSES) -> dict:
    model.eval()
    io = io or model_io("meshsegnet")
    mious, tooth_mious, accs = [], [], []
    for batch in loader:
        with torch.autocast(device.type, dtype=amp_dtype, enabled=amp_on):
            logits = io.forward(model, batch, device)
        pred = logits.argmax(1).cpu().numpy()
        y = batch["y"].numpy()
        for s, e in batch["segs"].tolist():
            mious.append(miou(y[s:e], pred[s:e], num_classes))
            tooth_mious.append(miou(y[s:e], pred[s:e], num_classes, include_background=False))
            accs.append(accuracy(y[s:e], pred[s:e]))
    return {"val_miou": float(np.nanmean(mious)), "val_tooth_miou": float(np.nanmean(tooth_mious)),
            "val_acc": float(np.nanmean(accs))}


def _atomic_save(obj, path: Path) -> None:
    tmp = path.with_suffix(".tmp")
    torch.save(obj, tmp)
    os.replace(tmp, path)


def train(cfg: dict, resume: bool = True) -> dict:
    tc = cfg["train"]
    out = Path(tc["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    save_config(cfg, out / "config.yaml")
    seed_everything(int(tc["seed"]))
    device = pick_device(tc.get("device", "auto"))
    if device.type == "cpu":
        torch.set_num_threads(max(1, os.cpu_count() or 1))
    fc = FeatureConfig(**cfg["features"])
    aug = dict(cfg["augment"])
    aug["crop_radius_mm"] = tuple(aug["crop_radius_mm"])
    ac = AugmentConfig(**aug)

    train_files = resolve_files(cfg, cfg["data"]["train_subsets"])
    val_files = resolve_files(cfg, [cfg["data"]["val_subset"]]) if cfg["data"].get("val_subset") else []
    if not train_files:
        raise RuntimeError("no training scans found: check data.processed_dirs / data.split_file")
    print(f"[data] train scans: {len(train_files)}  val scans: {len(val_files)}  device: {device}")

    nw = int(tc["num_workers"])
    io = model_io(cfg["model"]["name"], cfg["model"])
    train_ds = PreparedScans(train_files, fc, ac, cfg["data"].get("max_faces"), seed=int(tc["seed"]),
                             sample_fn=io.sample)
    loader = DataLoader(train_ds, batch_size=int(tc["batch_size"]), shuffle=True, num_workers=nw,
                        collate_fn=io.collate, drop_last=len(train_ds) > int(tc["batch_size"]),
                        persistent_workers=nw > 0, pin_memory=device.type == "cuda")
    val_loader = None
    if val_files:
        val_loader = DataLoader(PreparedScans(val_files, fc, None, sample_fn=io.sample), batch_size=1, shuffle=False,
                                num_workers=min(nw, 2), collate_fn=io.collate)

    ncls = n_classes(cfg)
    model = build_model(cfg["model"]["name"], **{k: v for k, v in cfg["model"].items() if k not in ("name", "num_classes")},
                        num_classes=ncls).to(device)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"[model] {cfg['model']['name']}  parameters: {n_params / 1e6:.2f} M")
    if tc.get("init_checkpoint"):
        # weights_only: the starting model may come from another machine
        state = torch.load(tc["init_checkpoint"], map_location=device, weights_only=True)["model"]
        res = model.load_state_dict(state, strict=False)
        print(f"[init] weights from {tc['init_checkpoint']} (missing={len(res.missing_keys)}, "
              f"unexpected={len(res.unexpected_keys)})")

    opt = torch.optim.AdamW(model.parameters(), lr=float(tc["lr"]), weight_decay=float(tc["weight_decay"]))
    steps_per_epoch = max(len(loader), 1)
    # planned epochs can shrink once to fit train.time_budget_minutes; the cosine follows it
    plan = {"epochs": int(tc["epochs"])}
    warm = int(float(tc["warmup_epochs"]) * steps_per_epoch)
    floor = float(tc["min_lr"]) / float(tc["lr"])

    def lr_lambda(step):
        if step < warm:
            return (step + 1) / max(warm, 1)
        total = plan["epochs"] * steps_per_epoch
        prog = min(1.0, (step - warm) / max(total - warm, 1))
        return floor + (1 - floor) * 0.5 * (1 + math.cos(math.pi * prog))

    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_lambda)
    amp_on, amp_dtype, scaler = _amp_settings(device, tc.get("amp", "none"))

    start_epoch, best, prior_seconds, budget_set = 0, -1.0, 0.0, False
    last_path, best_path = out / "last.pt", out / "best.pt"
    if resume and last_path.exists():
        ck = torch.load(last_path, map_location=device, weights_only=True)   # brief §7 (audit P3-03)
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["optimizer"])
        sched.load_state_dict(ck["scheduler"])
        if scaler is not None and ck.get("scaler"):
            scaler.load_state_dict(ck["scaler"])
        start_epoch, best = int(ck["epoch"]) + 1, float(ck.get("best_metric", -1.0))
        ck_cfg_epochs = int(ck.get("config", {}).get("train", {}).get("epochs", plan["epochs"]))
        if ck_cfg_epochs == plan["epochs"]:  # same config: keep the (possibly budget-shortened) plan
            plan["epochs"] = int(ck.get("planned_epochs", plan["epochs"]))
        prior_seconds = float(ck.get("train_seconds", 0.0))
        budget_set = bool(ck.get("budget_set", False))
        print(f"[resume] from epoch {start_epoch}/{plan['epochs']} (best val mIoU {best:.4f}, "
              f"{prior_seconds / 60:.1f} min already trained)")

    wandb_run = None
    if cfg["logging"].get("wandb"):
        import wandb

        wandb_run = wandb.init(project=cfg["logging"]["wandb_project"],
                               entity=cfg["logging"].get("wandb_entity"),
                               name=cfg["experiment"], config=cfg, resume="allow")

    log_path = out / "metrics.csv"
    fields = ["epoch", "train_loss", "train_ce", "train_dice", "val_miou", "val_tooth_miou",
              "val_acc", "lr", "epoch_minutes"]
    if not log_path.exists():
        with open(log_path, "w", newline="") as fh:
            csv.writer(fh).writerow(fields)

    t_start = time.time()
    max_min = tc.get("max_minutes")
    budget = tc.get("time_budget_minutes")
    stop = False
    row = {}
    epoch = start_epoch
    while epoch < plan["epochs"]:
        train_ds.set_epoch(epoch)
        model.train()
        t_ep = time.time()
        sums = {"loss": 0.0, "ce": 0.0, "dice": 0.0}
        n = 0
        for step, batch in enumerate(loader):
            y = batch["y"].to(device, non_blocking=True)
            with torch.autocast(device.type, dtype=amp_dtype, enabled=amp_on):
                logits = io.forward(model, batch, device)
            loss, parts = segmentation_loss(logits, y, ncls, float(tc["dice_weight"]))
            opt.zero_grad(set_to_none=True)
            if scaler is not None:
                scaler.scale(loss).backward()
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), float(tc["grad_clip"]))
                scaler.step(opt)
                scaler.update()
            else:
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), float(tc["grad_clip"]))
                opt.step()
            sched.step()
            sums["loss"] += float(loss.detach())
            sums["ce"] += parts["ce"]
            sums["dice"] += parts["dice"]
            n += 1
            if tc["log_every"] and (step + 1) % int(tc["log_every"]) == 0:
                print(f"  epoch {epoch + 1} step {step + 1}/{steps_per_epoch} "
                      f"loss {sums['loss'] / n:.4f} lr {sched.get_last_lr()[0]:.2e}", flush=True)
            if max_min and (prior_seconds + time.time() - t_start) / 60 > float(max_min):
                stop = True
                break
        row = {"epoch": epoch + 1, "train_loss": sums["loss"] / max(n, 1),
               "train_ce": sums["ce"] / max(n, 1), "train_dice": sums["dice"] / max(n, 1),
               "lr": sched.get_last_lr()[0], "epoch_minutes": (time.time() - t_ep) / 60}
        if val_loader is not None and ((epoch + 1) % int(tc["val_every"]) == 0 or stop
                                       or epoch + 1 >= plan["epochs"]):
            row.update(validate(model, val_loader, device, amp_on, amp_dtype, io, ncls))
        done = epoch + 1
        elapsed = time.time() - t_start
        per_epoch = elapsed / max(done - start_epoch, 1)
        if budget and not budget_set and done - start_epoch >= 2:
            # the first two epochs include worker start-up; from here the pace is representative
            fit = done + int((float(budget) * 60 - prior_seconds - elapsed) / per_epoch)
            new = max(done + 1, min(plan["epochs"], fit))
            if new < plan["epochs"]:
                print(f"[budget] {per_epoch:.0f} s/epoch: {plan['epochs']} -> {new} epochs to fit "
                      f"{budget} min (learning-rate schedule adjusted)", flush=True)
                plan["epochs"] = new
            budget_set = True
        if device.type == "cuda" and done == start_epoch + 1:
            print(f"[gpu] peak memory {torch.cuda.max_memory_allocated() / 1e9:.1f} GB of "
                  f"{torch.cuda.get_device_properties(0).total_memory / 1e9:.0f} GB", flush=True)
        metric = row.get("val_miou", -row["train_loss"])
        ckpt = {"model": model.state_dict(), "optimizer": opt.state_dict(),
                "scheduler": sched.state_dict(), "scaler": scaler.state_dict() if scaler else None,
                "epoch": epoch, "best_metric": max(best, metric), "config": cfg,
                "meta": model_meta(cfg), "planned_epochs": plan["epochs"],
                "train_seconds": prior_seconds + elapsed, "budget_set": budget_set}
        _atomic_save(ckpt, last_path)
        if metric > best:
            best = metric
            _atomic_save(ckpt, best_path)
        if tc.get("save_every") and done % int(tc["save_every"]) == 0:
            _atomic_save(ckpt, out / f"epoch_{done:03d}.pt")
        with open(log_path, "a", newline="") as fh:
            csv.writer(fh).writerow([row.get(k, "") for k in fields])
        msg = " ".join(f"{k}={v:.4f}" for k, v in row.items() if isinstance(v, float))
        eta = (plan["epochs"] - done) * per_epoch / 60
        print(f"[epoch {done}/{plan['epochs']}] {msg} eta={eta:.0f}min", flush=True)
        if wandb_run is not None:
            wandb_run.log(row, step=done)
        if stop:
            print(f"[stop] max_minutes={max_min} reached; resume later with the same command")
            break
        epoch += 1
    if wandb_run is not None:
        wandb_run.finish()
    return {"best_metric": best, "last_epoch": row.get("epoch"), "planned_epochs": plan["epochs"],
            "out_dir": str(out)}
