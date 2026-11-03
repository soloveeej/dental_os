"""Write prediction results: labels JSON, coloured PLY, per-tooth crown STLs, report, preview."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .fdi import colors_for_classes
from .geometry import vertex_to_face_labels
from .io import instances_from_labels, save_ply, save_stl, write_labels_json


def crown_meshes(V: np.ndarray, F: np.ndarray, labels_fdi: np.ndarray):
    """Faces whose majority vertex label is the tooth -> one submesh per FDI code."""
    flab = vertex_to_face_labels(F, labels_fdi)
    lab = labels_fdi[F]
    majority = (lab == flab[:, None]).sum(1) >= 2
    out = {}
    for code in np.unique(flab):
        if code <= 0:
            continue
        m = (flab == code) & majority
        Fs = F[m]
        used = np.unique(Fs)
        remap = -np.ones(len(V), dtype=np.int64)
        remap[used] = np.arange(len(used))
        out[int(code)] = (V[used], remap[Fs])
    return out


def export_prediction(out_dir, name: str, V: np.ndarray, F: np.ndarray, res: dict,
                      crowns: bool = True, render: bool = True, meta: dict | None = None) -> None:
    """``meta`` goes into the labels JSON (e.g. status 'auto' for pre-labels nobody reviewed)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fdi = res["labels"]
    jaw = res["report"]["jaw"]
    write_labels_json(out / f"{name}.json", fdi, jaw, name, instances_from_labels(fdi), meta=meta)
    save_ply(out / f"{name}_segmented.ply", V, F, colors=colors_for_classes(res["classes"]),
             labels=fdi)
    if crowns:
        for code, (Vc, Fc) in crown_meshes(V, F, fdi).items():
            save_stl(out / "crowns" / f"{name}_{code}.stl", Vc, Fc)
    with open(out / f"{name}_report.json", "w") as fh:
        json.dump(res["report"], fh, indent=2, ensure_ascii=False)
    if render:
        from .render import render_panels

        Vc = res["canonical_vertices"]
        fcls = vertex_to_face_labels(F, res["classes"])
        ffdi = vertex_to_face_labels(F, fdi)
        title = f"{name}: {res['report']['n_teeth']} teeth" + (
            " - NEEDS REVIEW" if res["report"]["needs_review"] else "")
        render_panels(out / f"{name}_preview.png", [(Vc, F, fcls, title, ffdi)], size=6.0)
