"""CONV-05: frame diagnostics of the scans whose canonical frame failed (Phase 2, stage 2).

For every listed scan: the numbers of the CONV-02 measurement (``handedness.measure``: orientation cues, the x of
each quadrant and of the two central incisors in the estimated frame), every scalar the frame estimate records
about itself, and a PNG with the scan in the estimated frame — occlusal view with the frame's midline (x = 0) and
the side view — coloured by the ground-truth teeth. Renders show public dataset scans only; the CSV holds numbers.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np


def _render(path, Vc, F, vertex_fdi, jaw: str, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from alignerseg.fdi import colors_for_classes, fdi_to_class
    from alignerseg.geometry import vertex_to_face_labels
    from alignerseg.render import _draw, _maybe_decimate, tooth_label_positions

    from .document import v1_codes

    fdi = v1_codes(np.asarray(vertex_fdi))
    fcls = vertex_to_face_labels(F, fdi_to_class(fdi, jaw))
    ffdi = vertex_to_face_labels(F, np.where((fdi > 0) & (fdi < 99), fdi, 0))
    V, F2, fcls, ffdi = _maybe_decimate(np.asarray(Vc, dtype=np.float64), np.asarray(F), fcls, ffdi)
    rgb = colors_for_classes(fcls)
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.2), gridspec_kw={"width_ratios": [1.25, 1]})
    _draw(axes[0], V, F2, rgb, "occlusal view in the estimated frame (+y anterior)",
          tooth_label_positions(V, F2, fcls, ffdi), "top")
    axes[0].axvline(0.0, color="red", lw=0.9, ls="--")
    axes[0].text(0.0, float(V[:, 1].max()) + 1.0, "frame midline x = 0", color="red", fontsize=7, ha="center")
    _draw(axes[1], V, F2, rgb, "side view (crowns up, anterior to the right)", None, "side")
    fig.suptitle(title, fontsize=9)
    fig.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _one(job) -> dict:
    from alignerseg.canonical import estimate_frame
    from alignerseg.fdi import normalize_jaw
    from alignerseg.geometry import clean_mesh

    from .bench import load_scan
    from .handedness import measure

    name, src, out_dir, reasons = job
    row = {"name": name, "reasons": reasons}
    try:
        V, F, gt, _ = load_scan(src)
        jaw = normalize_jaw(gt.get("jaw") or name.rsplit("_", 1)[1].rstrip("0123456789"))
        row.update(measure(V, F, gt["labels"], jaw))
        Vc, Fc, _, _ = clean_mesh(np.asarray(V, float), np.asarray(F, np.int64))
        frame = estimate_frame(Vc, Fc)
        for k, v in (frame.quality or {}).items():
            if isinstance(v, (bool, int, float, np.integer, np.floating)) or (isinstance(v, str) and len(v) < 40):
                row[f"q_{k}"] = v.item() if hasattr(v, "item") else v
        if out_dir:
            _render(Path(out_dir) / "renders" / f"{name}.png", frame.apply(np.asarray(V, float)), np.asarray(F),
                    gt["labels"], jaw, f"{name} - {reasons}")
    except Exception as exc:  # noqa: BLE001 - one bad scan must not stop the diagnostics
        row["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    return row


def read_scan_list(path) -> list[tuple[str, str]]:
    """(name, reasons) from a CSV with ``name`` and ``reasons`` columns, or one name per line."""
    text = Path(path).read_text().splitlines()
    if text and text[0].startswith("name,"):
        return [(r["name"], r.get("reasons", "")) for r in csv.DictReader(text)]
    return [(t.strip(), "") for t in text if t.strip() and not t.startswith("#")]


def diagnose(items, sources: dict, out_dir, workers: int = 1, render: bool = True, log=print) -> list[dict]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(n, sources[n], str(out) if render else "", why) for n, why in items if n in sources]
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(_one, jobs, chunksize=2))
    else:
        rows = [_one(j) for j in jobs]
    rows += [{"name": n, "reasons": why, "error": "scan not found"} for n, why in items if n not in sources]
    cols = []
    for r in rows:
        cols += [c for c in r if c not in cols]
    with open(out / "frame_diagnostics.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    bad = [r for r in rows if r.get("error")]
    log(f"frame diagnostics: {len(rows) - len(bad)} scans" + (f", {len(bad)} failed" if bad else "")
        + (f"; renders in {out / 'renders'}" if render else ""))
    return rows
