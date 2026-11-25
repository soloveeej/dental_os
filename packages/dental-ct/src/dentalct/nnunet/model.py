"""Load and export trained nnU-Net models without nnU-Net's own file layout assumptions.

Accepted model paths:
* an nnU-Net training output folder (``.../<trainer>__<plans>__<config>/`` with plans.json,
  dataset.json and fold_*/checkpoint_*.pth), or any folder / zip containing one - e.g. the
  DentalSegmentator release ``Dataset112_DentalSegmentator_v100.zip``;
* a model exported with ``dentalct export-model`` (model.json + plans.json + dataset.json +
  weights_fold_*.pth with plain tensors only).

Checkpoints are opened with ``torch.load(weights_only=True)``; full pickle loading of a checkpoint
from elsewhere has to be allowed explicitly (``allow_pickle=True``) because a pickle can run code.
The network is built straight from the plans, so inference does not need our trainer classes.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .. import labels as L


@dataclass
class LoadedModel:
    predictor: object
    plans: dict
    dataset_json: dict
    configuration: str
    index_to_value: np.ndarray          # nnU-Net output index -> FDI-coded value (uint8 LUT)
    kind: str                           # "dentalct" | "dentalsegmentator" | "nnunet"
    spacing_zyx: tuple[float, float, float]
    transpose_forward: list[int]
    norm_scheme: str
    norm_props: dict
    intensity_reference: dict | None
    folds: list
    source: str
    meta: dict = field(default_factory=dict)
    weights_sha256: str | None = None   # sha256 over the weight files used (provenance, R-GEN-06)
    device: str = "cpu"


def weights_digest(files) -> str:
    """sha256 over the bytes of the weight files, in name order (provenance of every output)."""
    h = hashlib.sha256()
    for f in sorted(Path(x) for x in files):
        h.update(f.name.encode())
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):  # numeric: read buffer
                h.update(chunk)
    return h.hexdigest()


class ModelError(RuntimeError):
    pass


# ----------------------------------------------------------------------------------------------
# Finding the files
# ----------------------------------------------------------------------------------------------

def _extract_zip(path: Path) -> Path:
    out = Path(tempfile.mkdtemp(prefix="dentalct_model_"))
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.filename.startswith("/") or ".." in Path(info.filename).parts:
                raise ModelError(f"unsafe path in model archive: {info.filename!r}")
        z.extractall(out)
    return out


def find_model_dir(path: str | Path) -> Path:
    """The folder with plans.json + dataset.json + weights (fold_* or weights_fold_*.pth)."""
    p = Path(path)
    if p.is_file() and p.suffix.lower() == ".zip":
        p = _extract_zip(p)
    if not p.exists():
        raise FileNotFoundError(path)
    cands = []
    for plans in [p / "plans.json"] + sorted(p.rglob("plans.json")):
        d = plans.parent
        if not (d / "dataset.json").exists():
            continue
        has_w = any(d.glob("fold_*/checkpoint_*.pth")) or any(d.glob("weights_fold_*.pth"))
        if has_w and d not in cands:
            cands.append(d)
    if not cands:
        raise ModelError(f"{path}: no nnU-Net model (plans.json, dataset.json and checkpoints)")
    if len(cands) > 1:
        # several configurations: prefer 3d_fullres
        full = [c for c in cands if "3d_fullres" in c.name]
        cands = full or cands
    return cands[0]


def safe_torch_load(path, allow_pickle: bool = False):
    import torch

    try:
        try:
            from numpy._core import multiarray as ma
        except ImportError:  # numpy < 2
            from numpy.core import multiarray as ma
        safe = [np.dtype, np.ndarray, np.float64, np.float32, np.int64, np.int32,
                ma.scalar, ma._reconstruct]
        try:
            from numpy import dtypes as npd
            safe += [npd.Float64DType, npd.Float32DType, npd.Int64DType, npd.Int32DType]
        except ImportError:
            pass
        with torch.serialization.safe_globals(safe):
            return torch.load(path, map_location="cpu", weights_only=True)
    except Exception as exc:  # noqa: BLE001
        if not allow_pickle:
            raise ModelError(
                f"{Path(path).name}: cannot be opened in safe mode ({type(exc).__name__}: "
                f"{str(exc)[:200]}). If this file comes from a source you trust, pass "  # numeric: format
                "--allow-pickle") from exc
        return torch.load(path, map_location="cpu", weights_only=False)


# ----------------------------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------------------------

def _label_lut(dataset_json: dict) -> tuple[np.ndarray, str]:
    """nnU-Net index -> FDI-coded value, plus the model kind guessed from the class names."""
    dj_labels = dataset_json["labels"]
    meta = dataset_json.get("dentalct", {})
    lut = np.zeros(256, dtype=np.uint8)
    if meta.get("fdi_values"):
        for i, v in enumerate(meta["fdi_values"], start=1):
            lut[i] = v
        return lut, "dentalct"
    mapping = L.mapping_from_dataset_json(dj_labels)
    names = " ".join(str(k).lower() for k in dj_labels)
    kind = "dentalsegmentator" if ("skull" in names and "teeth" in names) else "nnunet"
    # dataset.json values are the network's output indices (consecutive)
    for idx, val in mapping.items():
        if 0 <= idx < 256:  # numeric: the label values of a uint8 map
            lut[idx] = 0 if val is None else val
    return lut, kind


def load_model(path, device: str = "cpu", folds=None, checkpoint: str = "checkpoint_final.pth",
               tile_step_size: float | None = None, use_mirroring: bool = False,
               allow_pickle: bool = False, threads: int | None = None) -> LoadedModel:
    """``tile_step_size``: the sliding window's step as a fraction of the patch (default ``prediction_tiles``)."""
    if tile_step_size is None:
        from ..params import load_params

        P = load_params()
        tile_step_size = float(P["prediction_tiles"]["step_fraction"])
    import torch
    from nnunetv2.inference.predict_from_raw_data import nnUNetPredictor
    from nnunetv2.utilities.get_network_from_plans import get_network_from_plans
    from nnunetv2.utilities.label_handling.label_handling import determine_num_input_channels
    from nnunetv2.utilities.plans_handling.plans_handler import PlansManager

    d = find_model_dir(path)
    plans = json.loads((d / "plans.json").read_text())
    dataset_json = json.loads((d / "dataset.json").read_text())
    meta = json.loads((d / "model.json").read_text()) if (d / "model.json").exists() else {}

    # weights: exported model or nnU-Net folds
    params, trainer_name, mirror_axes, used_folds, used_files = [], None, None, [], []
    if any(d.glob("weights_fold_*.pth")):
        files = sorted(d.glob("weights_fold_*.pth"))
        if folds is not None:
            files = [f for f in files if f.stem.replace("weights_fold_", "") in {str(x) for x in folds}]
        for f in files:
            ck = safe_torch_load(f, allow_pickle=False)
            used_files.append(f)
            params.append({k: v.float() for k, v in ck["network_weights"].items()})
            trainer_name = ck.get("trainer_name", trainer_name)
            mirror_axes = ck.get("inference_allowed_mirroring_axes", mirror_axes)
            used_folds.append(f.stem.replace("weights_fold_", ""))
        configuration = meta.get("configuration", "3d_fullres")
    else:
        fold_dirs = sorted(d.glob("fold_*"))
        if folds is not None:
            fold_dirs = [f for f in fold_dirs if f.name.replace("fold_", "") in {str(x) for x in folds}]
        for fd in fold_dirs:
            ck_path = fd / checkpoint
            if not ck_path.exists():
                alts = sorted(fd.glob("checkpoint_*.pth"))
                if not alts:
                    continue
                ck_path = alts[0]
            ck = safe_torch_load(ck_path, allow_pickle=allow_pickle)
            used_files.append(ck_path)
            params.append(ck["network_weights"])
            trainer_name = ck.get("trainer_name", trainer_name)
            mirror_axes = ck.get("inference_allowed_mirroring_axes", mirror_axes)
            used_folds.append(fd.name.replace("fold_", ""))
        parts = d.name.split("__")
        configuration = parts[2] if len(parts) == 3 else meta.get("configuration", "3d_fullres")  # numeric: 3 parts
    if not params:
        raise ModelError(f"{d}: no weights found for folds {folds}")

    pm = PlansManager(plans)
    cm = pm.get_configuration(configuration)
    n_in = determine_num_input_channels(pm, cm, dataset_json)
    lm = pm.get_label_manager(dataset_json)
    net = get_network_from_plans(cm.network_arch_class_name, cm.network_arch_init_kwargs,
                                 cm.network_arch_init_kwargs_req_import, n_in,
                                 lm.num_segmentation_heads, allow_init=False,
                                 deep_supervision=False)
    if threads:
        torch.set_num_threads(int(threads))
    dev = torch.device(device)
    predictor = nnUNetPredictor(tile_step_size=tile_step_size, use_gaussian=True,
                                use_mirroring=use_mirroring,
                                perform_everything_on_device=dev.type == "cuda", device=dev,
                                verbose=False, verbose_preprocessing=False, allow_tqdm=False)
    predictor.manual_initialization(net, pm, cm, params, dataset_json, trainer_name or "nnUNetTrainer",
                                    tuple(mirror_axes) if mirror_axes is not None else None)
    net.load_state_dict(params[0])
    net.to(dev)
    net.eval()

    lut, kind = _label_lut(dataset_json)
    tf = list(pm.transpose_forward)
    tb = list(pm.transpose_backward)
    sp_t = list(cm.spacing)
    spacing_zyx = tuple(float(sp_t[i]) for i in tb)
    props = plans.get("foreground_intensity_properties_per_channel", {}).get("0", {})
    return LoadedModel(predictor=predictor, plans=plans, dataset_json=dataset_json,
                       configuration=configuration, index_to_value=lut, kind=kind,
                       spacing_zyx=spacing_zyx, transpose_forward=tf,
                       norm_scheme=cm.normalization_schemes[0], norm_props=props,
                       intensity_reference=dataset_json.get("dentalct", {}).get("intensity_reference"),
                       folds=used_folds, source=str(d), meta=meta, weights_sha256=weights_digest(used_files),
                       device=str(dev))


# ----------------------------------------------------------------------------------------------
# Export
# ----------------------------------------------------------------------------------------------

def training_record(state: dict) -> dict:
    """What model.json keeps of a fold's ``dentalct_state.json`` (P1-11): the first session's settings, the planned
    epochs and each resumed session's settings where they changed (review of stage 6, M3; its recheck, N4)."""
    return {**(state.get("settings") or {}), "planned_epochs": state.get("planned_epochs"),
            **({"settings_on_resume": state["settings_on_resume"]} if state.get("settings_on_resume") else {})}


def export_model(results_dir, out_zip, folds=None, fp16: bool = True, extra_meta: dict | None = None,
                 checkpoint: str = "checkpoint_final.pth") -> Path:
    """A trained nnU-Net folder (our own pod run) -> a compact zip with plain-tensor weights."""
    import torch

    d = find_model_dir(results_dir)
    out_zip = Path(out_zip)
    tmp = Path(tempfile.mkdtemp(prefix="dentalct_export_"))
    try:
        stage = tmp / "model"
        stage.mkdir()
        shutil.copy(d / "plans.json", stage / "plans.json")
        shutil.copy(d / "dataset.json", stage / "dataset.json")
        parts = d.name.split("__")
        meta = {"configuration": parts[2] if len(parts) == 3 else "3d_fullres",  # numeric: a name's 3 parts
                "trainer": parts[0] if len(parts) == 3 else "",  # numeric: a name's 3 parts
                "plans": parts[1] if len(parts) == 3 else "",  # numeric: a name's 3 parts
                "exported": time.strftime("%Y-%m-%d %H:%M"), "fp16": fp16, "folds": []}
        meta.update(extra_meta or {})
        for fd in sorted(d.glob("fold_*")):
            f = fd.name.replace("fold_", "")
            if folds is not None and f not in {str(x) for x in folds}:
                continue
            ck_path = fd / checkpoint
            if not ck_path.exists():
                continue
            ck = torch.load(ck_path, map_location="cpu", weights_only=False)   # our own run
            # the decoder keeps a reference to the encoder, so the state dict lists encoder tensors
            # twice; convert each storage once to keep them shared (half the file size)
            w, seen = {}, {}
            for k, v in ck["network_weights"].items():
                key = (v.data_ptr(), str(v.dtype), tuple(v.shape))
                if key not in seen:
                    seen[key] = v.half() if fp16 and v.is_floating_point() else v
                w[k] = seen[key]
            mirror = ck.get("inference_allowed_mirroring_axes")
            torch.save({"network_weights": w, "trainer_name": ck.get("trainer_name", ""),
                        "inference_allowed_mirroring_axes": list(mirror) if mirror is not None else None,
                        "current_epoch": int(ck.get("current_epoch", 0))},
                       stage / f"weights_fold_{f}.pth")
            meta["folds"].append(f)
            meta.setdefault("epochs", {})[f] = int(ck.get("current_epoch", 0))
            # the trainer's own numbers, as the run wrote them (dental-ct audit of 17.11.2026, P1-11)
            state = fd / "dentalct_state.json"
            if state.is_file():
                meta.setdefault("training", {})[f] = training_record(json.loads(state.read_text(encoding="utf-8")))
        if not meta["folds"]:
            raise ModelError(f"{d}: no {checkpoint} in any fold")
        (stage / "model.json").write_text(json.dumps(meta, indent=2))
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_STORED) as z:
            for f in sorted(stage.iterdir()):
                z.write(f, f"model/{f.name}")
        return out_zip
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
