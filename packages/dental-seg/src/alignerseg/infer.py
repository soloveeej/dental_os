"""Inference: raw scan -> FDI label per vertex, crowns, QA report."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch

from .dataset import FeatureConfig, mirror_x
from .fdi import NUM_CLASSES, class_to_fdi, normalize_jaw, tooth_name
from .geometry import barycenters, face_adjacency, face_areas, unique_edges, vertex_areas
from .numbering import NumberingConfig, model_config, renumber_teeth
from .postprocess import (check_numbering, cleanup_islands, drop_small_teeth, graphcut_faces,
                          interpolate_to_vertices, refine_vertices, tidy_flags, tidy_last_molars)
from .preprocess import PrepConfig, prepare_mesh
from .train import load_model_from_checkpoint, pick_device


@dataclass
class InferConfig:
    graphcut: bool = True
    lam: float = 1.0
    # full-resolution boundary refinement: off until it is A/B-tested on real scans
    # (synthetic height-field meshes have stretched wall triangles and cannot judge it)
    refine_full: bool = False
    refine_lam: float = 0.3
    band_mm: float = 1.0
    min_island_mm2: float = 2.0
    tidy_molars: bool = True  # merge a second molar split into "7" + "8", drop "8" patches on the gum
    # numbering check along the arch from crown widths and spaces (numbering.py):
    # "flag" (default) only flags scans whose numbering is ambiguous; "apply" also rewrites the
    # numbers; "off" skips it. On the Teeth3DS+ test (28.10.2026) rewriting gave no gain (11 of 591
    # scans changed, mIoU 0.884 either way), while the ambiguity flag marked 5% of scans, 71% of
    # them truly bad (mIoU < 0.8).
    renumber: str = "flag"
    numbering: NumberingConfig = field(default_factory=NumberingConfig)
    # numbering v2 (dental-seg stage 4, D-63): a fitted model (dentalseg.numbering2) replaces the hand-set terms;
    # None keeps v1. Not adopted yet: it is measured offline first.
    numbering_model: dict | None = None
    keep_unrenumbered: bool = False  # also return the labels before renumbering (A/B in evaluate)
    min_tooth_confidence: float = 0.80
    tta: int = 0  # extra forward passes with small rotations (averaged)
    tta_mirror: bool = False  # also every view mirrored left-right (side classes swapped back)
    # dental-seg stage 4 (G-50): a predicted tooth smaller than this fraction of the scan's median predicted tooth
    # (vertices at full resolution) becomes gingiva; 0 = off (the default until it is measured and adopted)
    min_tooth_fraction: float = 0.0
    min_tooth_merge: bool = False  # the merge variant (D-68): a fragment joins the tooth it touches, else gingiva


def swap_sides(p: np.ndarray) -> np.ndarray:
    """Class probabilities of a mirrored scan back on the original sides (1..8 <-> 9..16)."""
    q = p.copy()
    q[:, 1:9], q[:, 9:17] = p[:, 9:17], p[:, 1:9]
    return q


class Predictor:
    def __init__(self, checkpoint, device: str = "auto", cfg: InferConfig | None = None):
        self.device = pick_device(device)
        self.model, self.meta, _ = load_model_from_checkpoint(checkpoint, self.device)
        from .models import model_io

        self.io = model_io(self.meta["model"]["name"], self.meta["model"])
        self.fc = FeatureConfig(**self.meta["features"])
        self.prep_cfg = PrepConfig(target_faces=int(self.meta["target_faces"]))
        self.cfg = cfg or InferConfig()

    @torch.no_grad()
    def _probs(self, V: np.ndarray, F: np.ndarray) -> np.ndarray:
        views = [np.eye(3)]
        rng = np.random.default_rng(0)
        for _ in range(self.cfg.tta):
            ax = rng.normal(size=3)
            ax /= np.linalg.norm(ax)
            a = np.deg2rad(rng.uniform(-8, 8))
            k = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
            views.append(np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * (k @ k))
        passes = [(R, False) for R in views] + ([(R, True) for R in views] if self.cfg.tta_mirror else [])
        acc = None
        for R, mirrored in passes:
            Vr, Fr = V @ R.T, F
            if mirrored:  # x -> -x with the faces re-wound; the face order stays the same
                Vr, Fr, _ = mirror_x(Vr, Fr, np.zeros(len(F), dtype=np.int64))
            logits = self.io.forward(self.model, self.io.collate([self.io.sample(Vr, Fr, self.fc)]), self.device)
            p = logits.float().softmax(-1).cpu().numpy()
            if mirrored:
                p = swap_sides(p)
            acc = p if acc is None else acc + p
        return acc / len(passes)

    def predict(self, V: np.ndarray, F: np.ndarray, jaw: str, name: str = "scan",
                flip_occlusal: bool = False, flip_anterior: bool = False, x_shift_mm: float = 0.0) -> dict:
        jaw = normalize_jaw(jaw)
        t0 = time.time()
        timings = {}
        prep = prepare_mesh(V, F, self.prep_cfg, flip_occlusal=flip_occlusal, flip_anterior=flip_anterior,
                            x_shift_mm=x_shift_mm)
        frame = prep["frame"]
        Vd, Fd = prep["vertices"].astype(np.float64), prep["faces"].astype(np.int64)
        timings["prepare_s"] = time.time() - t0

        t = time.time()
        probs = self._probs(Vd, Fd)
        timings["network_s"] = time.time() - t

        t = time.time()
        lab_d = probs.argmax(1)
        if self.cfg.graphcut:
            lab_d = graphcut_faces(Vd, Fd, probs, lam=self.cfg.lam)
        pairs, edge_v = face_adjacency(Fd, len(Vd))
        lab_d, clean_rep = cleanup_islands(len(Fd), pairs, lab_d, face_areas(Vd, Fd),
                                           self.cfg.min_island_mm2)
        clean_rep["tidy"] = []
        if self.cfg.tidy_molars:
            lab_d, clean_rep["tidy"] = tidy_last_molars(Vd, Fd, lab_d, pairs, edge_v)
            if clean_rep["tidy"]:  # the class is gone: move its probability too, or the full-resolution
                probs = probs.copy()  # interpolation brings it back at region borders
                for n in clean_rep["tidy"]:
                    probs[:, n["to"]] += probs[:, n["from"]]
                    probs[:, n["from"]] = 0.0
        lab_before, probs_before = lab_d, probs
        num = {"applied": False, "changes": [], "margin": float("inf")}
        mode = {True: "apply", False: "off"}.get(self.cfg.renumber, self.cfg.renumber)
        if mode in ("flag", "apply"):
            new_lab, new_probs, num = renumber_teeth(Vd, Fd, lab_d, probs, jaw, self.cfg.numbering,
                                                     model=self.cfg.numbering_model)
            if mode == "apply":
                lab_d, probs = new_lab, new_probs
            elif num.get("applied"):          # flag only: keep the network's numbers, note the proposal
                num = dict(num, applied=False, proposed=num["changes"], changes=[])
        clean_rep["numbering"] = num
        timings["graphcut_s"] = time.time() - t

        # ---- full resolution (all original vertices, in the canonical frame)
        t = time.time()
        Vc = frame.apply(V)
        lab_v = self._full_resolution(V, F, Vc, Vd, Fd, lab_d, probs, clean_rep)
        clean_rep["small_teeth"] = []
        if self.cfg.min_tooth_fraction > 0:          # stage 4, G-50: fragments -> gingiva (off by default)
            lab_v, clean_rep["small_teeth"] = drop_small_teeth(
                lab_v, self.cfg.min_tooth_fraction, edges=unique_edges(F) if self.cfg.min_tooth_merge else None)
            if clean_rep["small_teeth"]:             # the decimated result follows, so that later readers agree
                lab_d, probs = lab_d.copy(), probs.copy()
                for n in clean_rep["small_teeth"]:
                    lab_d[lab_d == n["class"]] = n["into"]
                    probs[:, n["into"]] += probs[:, n["class"]]
                    probs[:, n["class"]] = 0.0
        alt = None
        if self.cfg.keep_unrenumbered and num.get("applied"):
            alt = class_to_fdi(self._full_resolution(V, F, Vc, Vd, Fd, lab_before, probs_before, {}), jaw)
        timings["full_res_s"] = time.time() - t

        fdi = class_to_fdi(lab_v, jaw)
        report = self._report(name, jaw, Vc, F, lab_v, fdi, probs, lab_d, Vd, Fd, frame, clean_rep)
        timings["total_s"] = time.time() - t0
        report["timings"] = {k: round(v, 3) for k, v in timings.items()}
        return {"labels": fdi, "classes": lab_v, "report": report, "frame": frame,
                "decimated": {"vertices": Vd, "faces": Fd, "classes": lab_d, "probs": probs,
                              "classes_before_renumber": lab_before},
                "canonical_vertices": Vc, "numbering": num, "labels_no_renumber": alt}

    def _full_resolution(self, V, F, Vc, Vd, Fd, lab_d, probs, clean_rep) -> np.ndarray:
        onehot = np.eye(NUM_CLASSES)[lab_d]
        p_full = interpolate_to_vertices(Vc, barycenters(Vd, Fd), 0.5 * probs + 0.5 * onehot)
        lab_v = p_full.argmax(1)
        if self.cfg.refine_full:
            lab_v = refine_vertices(Vc, F, lab_v, p_full, lam=self.cfg.refine_lam,
                                    band_mm=self.cfg.band_mm)
            e = unique_edges(F)
            lab_v, rep_v = cleanup_islands(len(V), e, lab_v, vertex_areas(Vc, F),
                                           self.cfg.min_island_mm2)
            if "removed_tooth_pieces" in clean_rep:
                clean_rep["removed_tooth_pieces"] = sorted(set(clean_rep["removed_tooth_pieces"]) |
                                                          set(rep_v["removed_tooth_pieces"]))
        return lab_v

    def _report(self, name, jaw, Vc, F, lab_v, fdi, probs, lab_d, Vd, Fd, frame, clean_rep):
        area_d = face_areas(Vd, Fd)
        conf = probs.max(1)
        teeth = []
        flags = []
        for c in sorted(int(x) for x in np.unique(lab_v) if x > 0):
            code = int(class_to_fdi(np.array([c]), jaw)[0])
            m = lab_d == c
            mean_conf = float((conf[m] * area_d[m]).sum() / max(area_d[m].sum(), 1e-9)) if m.any() else 0.0
            entry = {"fdi": code, "name": tooth_name(code), "n_vertices": int((lab_v == c).sum()),
                     "confidence": round(mean_conf, 3)}
            if mean_conf < self.cfg.min_tooth_confidence:
                entry["needs_review"] = True
                flags.append(f"low confidence on tooth {code} ({mean_conf:.2f})")
            teeth.append(entry)
        numbering = check_numbering(barycenters(Vd, Fd), lab_d, area_d)
        flags += [f"numbering: {s}" for s in numbering]
        if clean_rep["removed_tooth_pieces"]:
            codes = class_to_fdi(np.array(clean_rep["removed_tooth_pieces"]), jaw).tolist()
            flags.append(f"label split across separate regions (possible duplicate numbering): {codes}")
        flags += [f"orientation: {w}" for w in frame.quality.get("warnings", [])]
        if len(teeth) < 10:
            flags.append(f"only {len(teeth)} teeth found")
        fixes = []
        for n in clean_rep.get("tidy", []):
            src = int(class_to_fdi(np.array([n["from"]]), jaw)[0])
            dst = int(class_to_fdi(np.array([n["to"]]), jaw)[0]) if n["to"] else 0
            fixes.append(f"{src} -> {dst or 'gingiva'}: {n['reason']}")
        flags += tidy_flags(clean_rep.get("tidy", []), jaw)    # G-56: the tooth count changed -> review (EC-02)
        for n in clean_rep.get("small_teeth", []):
            src = int(class_to_fdi(np.array([n["class"]]), jaw)[0])
            dst = int(class_to_fdi(np.array([n["into"]]), jaw)[0]) if n.get("into") else "gingiva"
            fixes.append(f"{src} -> {dst}: {n['n_vertices']} vertices, {n['n_vertices'] / n['median']:.2f} of the "
                         f"scan's median tooth (a fragment)")
        num = clean_rep.get("numbering") or {}
        if num.get("applied"):
            pairs = ", ".join(f"{int(class_to_fdi(np.array([o]), jaw)[0])} -> {int(class_to_fdi(np.array([n]), jaw)[0])}"
                              for o, n in num["changes"])
            fixes.append(f"renumbered {pairs}: crown widths and spaces between teeth (missing teeth?)")
            flags.append(f"numbering changed automatically ({pairs}): check")
        margin = num.get("margin", float("inf"))
        ambiguous = model_config(self.cfg.numbering_model, self.cfg.numbering).ambiguous_margin
        if margin is not None and np.isfinite(margin) and margin < ambiguous:
            flags.append(f"numbering uncertain (margin {margin:.1f}): check")
        return {"name": name, "jaw": jaw, "n_teeth": len(teeth), "teeth": teeth,
                "needs_review": bool(flags), "flags": flags, "auto_fixes": fixes,
                "numbering": {k: (num[k] if not isinstance(num[k], float) or np.isfinite(num[k]) else None)
                              for k in ("applied", "gain", "margin", "scale", "reason") if k in num},
                "orientation": {k: v for k, v in frame.quality.items() if k != "warnings"}}


class ModelChooser:
    """The intraoral model for open scans; for a closed model with a base (plaster / printed
    model: the canonical frame reports occlusal_method 'base') the base model, if given.
    Same ``predict`` interface as :class:`Predictor`; the report says which model ran."""

    def __init__(self, intraoral: Predictor, base: Predictor | None = None,
                 names: tuple[str, str] = ("intraoral", "base")):
        self.intraoral, self.base, self.names = intraoral, base, names
        self.cfg = intraoral.cfg

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False, x_shift_mm=0.0) -> dict:
        res = self.intraoral.predict(V, F, jaw, name, flip_occlusal, flip_anterior, x_shift_mm)
        used = self.names[0]
        if self.base is not None and res["report"].get("orientation", {}).get("occlusal_method") == "base":
            res = self.base.predict(V, F, jaw, name, flip_occlusal, flip_anterior, x_shift_mm)
            used = self.names[1]
        res["report"]["model"] = used
        return res


def predict_file(predictor: Predictor, mesh_path, jaw: str | None, out_dir, crowns: bool = True,
                 render: bool = True, flip_occlusal: bool = False) -> dict:
    from .export import export_prediction
    from .io import jaw_from_name, load_mesh

    mesh_path = Path(mesh_path)
    jaw = jaw or jaw_from_name(mesh_path.stem)
    if jaw is None:
        raise ValueError(f"{mesh_path.name}: jaw unknown, pass --jaw upper|lower")
    mesh = load_mesh(mesh_path)
    res = predictor.predict(mesh.vertices, mesh.faces, jaw, mesh_path.stem, flip_occlusal)
    export_prediction(out_dir, mesh_path.stem, mesh.vertices, mesh.faces, res, crowns=crowns,
                      render=render, meta={"status": "auto"})   # model output: never trains unreviewed
    return res
