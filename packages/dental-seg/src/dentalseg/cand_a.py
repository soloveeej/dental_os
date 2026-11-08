"""Candidate A (Phase 2, ``docs/phase2/PLAN_uk.md``): two stages.

1. **Instances on the whole arch** - the first stage is a whole-arch model as it is (teeth3ds_v1 in the pilot): its
   full-resolution labels give each tooth's number and rough region.
2. **Each tooth at full resolution in its neighbourhood** - for every tooth of stage 1, the full-resolution faces
   inside a ball around it (the tooth's 98th-percentile radius plus ``margin_mm``) are cut out (a *crop*),
   decimated to at most ``crop_faces`` faces (still several
   times finer than the whole-arch input), and a refiner network decides per face "this tooth / not this tooth". Its
   input is the 15 face features in a crop-local frame plus stage 1's prior per face (this tooth / another tooth /
   gingiva). Per vertex, the tooth with the highest probability above one half wins; otherwise a vertex stage 1
   called a tooth becomes gingiva, and other codes (base, 255) stay.

Numbers stay those of stage 1 (numbering v2 is stage 4 of the plan). The refiner is trained on crops cut around
ground-truth teeth with a *simulated* stage-1 prior: the true region grown or shrunk by a few face rings, so that it
learns to correct boundaries rather than to copy them (``simulate_prior``).

Crop labels for training ride in one integer per face: ``target + 2 * prior`` (``alignerseg.models.point_transformer
.decode_prior``), so the standard training loop, augmentation and file format serve the refiner unchanged
(mirroring is off for crops: it would change the codes).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from alignerseg.geometry import face_adjacency, vertex_to_face_labels

PRIOR_GINGIVA, PRIOR_TARGET, PRIOR_OTHER = 0, 1, 2


@dataclass
class CropConfig:
    margin_mm: float = 2.5          # around the tooth: neighbours' near sides and the gingiva below the margin
    crop_faces: int = 8000          # decimated to at most this many faces
    min_tooth_vertices: int = 30


def crop_around(Vc: np.ndarray, F: np.ndarray, tooth_vertices: np.ndarray, cfg: CropConfig):
    """Faces of the full-resolution mesh (canonical frame) near one tooth: -> (face indices, centre, radius)."""
    P = Vc[tooth_vertices]
    centre = P.mean(0)
    radius = float(np.quantile(np.linalg.norm(P - centre, axis=1), 0.98)) + cfg.margin_mm
    bary = Vc[F].mean(1)
    faces = np.flatnonzero(np.linalg.norm(bary - centre, axis=1) <= radius)
    return faces, centre, radius


def crop_mesh(Vc, F, faces, centre, cfg: CropConfig):
    """The crop as its own mesh, centred on the tooth and decimated: -> (V crop-local, F, full-res vertex ids)."""
    from alignerseg.preprocess import decimate

    sub = F[faces]
    used = np.unique(sub)
    remap = -np.ones(len(Vc), np.int64)
    remap[used] = np.arange(len(used))
    V0, F0 = Vc[used] - centre, remap[sub]
    if len(F0) > cfg.crop_faces:
        V1, F1 = decimate(V0, F0, cfg.crop_faces)[:2]
    else:
        V1, F1 = V0, F0
    return np.asarray(V1, np.float64), np.asarray(F1, np.int64), used, V0


def face_prior(V1, F1, V0, labels_full_crop, target_code) -> np.ndarray:
    """Stage-1 prior per decimated crop face from the full-resolution labels of the crop's vertices."""
    nn = cKDTree(V0).query(V1)[1]
    lab = np.asarray(labels_full_crop)[nn]
    vprior = np.where(lab == target_code, PRIOR_TARGET, np.where((lab > 0) & (lab < 99), PRIOR_OTHER, PRIOR_GINGIVA))
    return vertex_to_face_labels(F1, vprior)


def _rings(F, mask, n, grow: bool):
    pairs, _ = face_adjacency(F)
    m = mask.copy()
    for _ in range(n):
        a, b = pairs[:, 0], pairs[:, 1]
        if grow:
            add = np.zeros_like(m)
            add[a[m[b]]] = True
            add[b[m[a]]] = True
            m |= add
        else:
            rem = np.zeros_like(m)
            rem[a[~m[b]]] = True
            rem[b[~m[a]]] = True
            m &= ~rem
    return m


def simulate_prior(F1, true_target, true_other, rng, max_rings: int = 3):
    """A stage-1-like prior from ground truth: the target region grown or shrunk by up to ``max_rings`` face rings
    (other teeth follow), so boundary errors of a few tenths of a millimetre to a millimetre are seen in training."""
    n = int(rng.integers(0, max_rings + 1))
    grow = bool(rng.random() < 0.5)
    tgt = _rings(F1, true_target.astype(bool), n, grow) if n else true_target.astype(bool)
    oth = true_other.astype(bool) & ~tgt
    if grow is False and n:
        oth = _rings(F1, oth, n, True) & ~tgt         # a shrunk target leaves room the neighbours take
    return np.where(tgt, PRIOR_TARGET, np.where(oth, PRIOR_OTHER, PRIOR_GINGIVA))


def training_crops(name: str, V, F, labels_fdi, cfg: CropConfig, rng, frame=None):
    """Crops around every ground-truth tooth of one scan: yields (crop name, V, F, combined labels)."""
    from alignerseg.canonical import estimate_frame

    V = np.asarray(V, np.float64)
    F = np.asarray(F, np.int64)
    lab = np.asarray(labels_fdi, np.int64)
    frame = frame or estimate_frame(V, F)
    Vc = frame.apply(V)
    for code in sorted(int(c) for c in np.unique(lab) if 0 < c < 99):
        tv = np.flatnonzero(lab == code)
        if len(tv) < cfg.min_tooth_vertices:
            continue
        faces, centre, _ = crop_around(Vc, F, tv, cfg)
        V1, F1, used, V0 = crop_mesh(Vc, F, faces, centre, cfg)
        nn = cKDTree(V0).query(V1)[1]
        vl = lab[used][nn]
        fl = vertex_to_face_labels(F1, vl)
        target = (fl == code).astype(np.int64)
        other = ((fl > 0) & (fl < 99) & (fl != code)).astype(np.int64)
        prior = simulate_prior(F1, target, other, rng)
        yield f"{name}T{code}", V1, F1, target + 2 * prior


def write_training_crops(names, sources: dict, out_dir, cfg: CropConfig, seed: int = 0, log=print) -> list[dict]:
    """Crops of the listed scans as prepared files (``alignerseg.preprocess`` format) + crops.json (crop -> scan)."""
    from alignerseg.canonical import CanonicalFrame
    from alignerseg.preprocess import save_prepared

    from .bench import load_scan

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for k, name in enumerate(names):
        try:
            V, F, gt, _ = load_scan(sources[name])
            rng = np.random.default_rng([seed, int(hashlib.sha1(name.encode()).hexdigest()[:8], 16)])   # per scan
            jaw = "upper" if name.endswith("_upper") else "lower"
            for cname, V1, F1, y in training_crops(name.replace("_", ""), V, F, gt["labels"], cfg, rng):
                frame = CanonicalFrame(R=np.eye(3), center=np.zeros(3), quality={"crop_of": name})
                save_prepared(out / f"{cname}.npz", {"vertices": V1.astype(np.float32), "faces": F1.astype(np.int32),
                                                     "labels": y.astype(np.int16), "frame": frame}, jaw, cname,
                              {"crop_of": name})
                rows.append({"crop": cname, "scan": name, "faces": int(len(F1))})
        except Exception as exc:  # noqa: BLE001 - a scan that cannot be cropped is listed, never fatal
            rows.append({"crop": "", "scan": name, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
        if (k + 1) % 50 == 0:
            log(f"[crops] {k + 1}/{len(names)} scans, {sum(1 for r in rows if r.get('crop'))} crops")
    (out / "crops.json").write_text(json.dumps(rows, indent=0) + "\n", encoding="utf-8")
    return rows


def crop_split(scan_split: dict, rows: list[dict]) -> dict:
    """The crops' training split: a crop follows its scan's subset (validation stays by patient)."""
    where = {n: s for s, ns in scan_split.items() for n in ns}
    out = {"train": [], "val": [], "test": []}
    for r in rows:
        if r.get("crop") and where.get(r["scan"]) in out:
            out[where[r["scan"]]].append(r["crop"])
    return out


class TwoStagePredictor:
    """Stage 1 (any predictor with the ``alignerseg.infer.Predictor`` interface) + the crop refiner (a checkpoint
    trained on crops). ``predict`` returns stage 1's result with refined full-resolution labels; the report keeps
    how many vertices changed per tooth."""

    def __init__(self, stage1, refiner_checkpoint, device: str = "auto", crop: CropConfig | None = None):
        import torch  # noqa: F401  (the refiner is a torch model)

        from alignerseg.dataset import FeatureConfig
        from alignerseg.models import model_io
        from alignerseg.train import load_model_from_checkpoint, pick_device

        self.stage1 = stage1
        self.cfg = getattr(stage1, "cfg", None)
        self.device = pick_device(device)
        self.model, self.meta, _ = load_model_from_checkpoint(refiner_checkpoint, self.device)
        self.io = model_io(self.meta["model"]["name"], self.meta["model"])
        self.fc = FeatureConfig(**self.meta["features"])
        stored = (self.meta.get("model") or {}).get("crop") or {}      # the crop the refiner was trained on
        self.crop = crop or CropConfig(**{k: v for k, v in stored.items() if k in CropConfig.__dataclass_fields__})

    def refine(self, Vc, F, labels_fdi) -> tuple[np.ndarray, dict]:
        import torch

        lab = np.asarray(labels_fdi, np.int64)
        best = np.zeros(len(Vc))
        best_code = np.zeros(len(Vc), np.int64)
        touched = np.zeros(len(Vc), bool)
        for code in sorted(int(c) for c in np.unique(lab) if 0 < c < 99):
            tv = np.flatnonzero(lab == code)
            if len(tv) < self.crop.min_tooth_vertices:
                continue
            faces, centre, _ = crop_around(Vc, F, tv, self.crop)
            V1, F1, used, V0 = crop_mesh(Vc, F, faces, centre, self.crop)
            prior = face_prior(V1, F1, V0, lab[used], code)
            s = self.io.sample(V1, F1, self.fc, np.asarray(prior, np.int64) * 2)
            with torch.no_grad():
                p = self.io.forward(self.model, self.io.collate([s]), self.device).float().softmax(-1)[:, 1].cpu().numpy()
            # per full-resolution vertex of the crop: probability of the face nearest to it
            fb = V1[F1].mean(1)
            pv = p[cKDTree(fb).query(V0)[1]]
            upd = pv > best[used]
            best[used[upd]] = pv[upd]
            best_code[used[upd]] = code
            touched[used] = True
        out = lab.copy()
        keep = np.where((lab > 0) & (lab < 99), 0, lab)    # a tooth no crop keeps -> gingiva; base, 255 ... stay
        out[touched] = np.where(best[touched] >= 0.5, best_code[touched], keep[touched])
        changed = {int(c): int(((lab == c) != (out == c)).sum()) for c in np.unique(lab) if 0 < c < 99}
        return out, {"changed_vertices": int((out != lab).sum()), "per_tooth": changed}

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False, x_shift_mm=0.0) -> dict:
        from alignerseg.fdi import fdi_to_class

        res = self.stage1.predict(V, F, jaw, name, flip_occlusal, flip_anterior, x_shift_mm)
        Vc = res.get("canonical_vertices")
        if Vc is None:
            Vc = res["frame"].apply(V)
        new, rep = self.refine(np.asarray(Vc, np.float64), np.asarray(F, np.int64), res["labels"])
        res = dict(res, labels=new, classes=fdi_to_class(new, jaw))
        res["report"] = dict(res["report"], refiner=rep)
        return res
