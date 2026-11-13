"""Batch pre-labelling of anonymised clinic scans: input for the technician and for ``select``.

For every scan under ``input`` (``<ID>_upper.ply``, ``<ID>_lower2.ply`` ... from ``anonymize``):

    out/<name>.json             model labels (Teeth3DS layout) with meta.status = "auto": never
                                used for training until a technician has reviewed it
    out/<name>_segmented.ply    the scan with the labels: open it in the labeler
    out/<name>_preview.png      occlusal view with the numbers
    out/<name>_report.json      flags, confidences, orientation, numbering check
    out/summary.csv             one row per scan (teeth, missing positions, confidence, flags,
                                numbering margin, crowding and spacing along the arch)

An interrupted run continues where it stopped: scans already in summary.csv are skipped.
A scan declared mixed or primary dentition (``--dentition`` / ``--dentition-list``, dental-seg G-55) is not
pre-labelled: its row says "refused: ..." in ``error``, so ``select`` leaves it out.
"""

from __future__ import annotations

import csv
import datetime as dt
import re
import time
from pathlib import Path

import numpy as np

from . import __version__
from .dentition import NO_NUMBERS, refusal_reason, stage_of
from .io import MESH_EXTS, jaw_from_name, load_mesh
from .numbering import tooth_features
from .splits import patient_of

SUMMARY_FIELDS = ["name", "patient", "jaw", "tag", "visit", "n_teeth", "teeth", "missing",
                  "n_missing", "third_molars", "min_conf", "mean_conf", "n_flags", "flags",
                  "numbering_margin", "auto_fixes", "irregularity_mm", "crowding_mm", "spacing_mm",
                  "arch_width_mm", "arch_depth_mm", "occlusal_method", "n_faces_raw", "model",
                  "seconds", "error"]
_OUTPUT_SUFFIXES = ("_segmented", "_labeled", "_preview", "_report")
REFUSED = "refused: "        # an ``error`` that is a decision, not a failure: a declared mixed or primary dentition
_TAG = re.compile(r"_((?:upper|lower)(\d*)|unknown\d+)$")


def scan_tag(name: str) -> tuple[str, int]:
    """'K7Q2M9XA_lower2' -> ('lower2', 2); 'K7Q2M9XA_upper' -> ('upper', 1)."""
    m = _TAG.search(name)
    if not m:
        return "", 1
    return m.group(1), int(m.group(2)) if m.group(2) else 1


def find_scans(root) -> list[Path]:
    root = Path(root)
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    return [p for p in files if p.suffix.lower() in MESH_EXTS and not p.stem.endswith(_OUTPUT_SUFFIXES)
            and "crowns" not in p.parts]


def arch_metrics(V: np.ndarray, F: np.ndarray, labels: np.ndarray, probs: np.ndarray) -> dict:
    """Crowding / spacing proxies from the predicted teeth (canonical frame, teeth 1-7):

    irregularity_mm  RMS distance of the tooth centres from a smooth arch curve (displacement)
    crowding_mm      sum over neighbours of how much they overlap along the arch
                     ((width_a + width_b) / 2 - centre distance, beyond 0.3 mm)
    spacing_mm       sum of the spaces between neighbours beyond 0.5 mm (diastemas, extraction
                     spaces)
    Approximate by design: they rank scans for selection, they are not a diagnosis."""
    feat = tooth_features(V, F, labels, probs)
    out = {"irregularity_mm": "", "crowding_mm": "", "spacing_mm": ""}
    if feat is None:
        return out
    cls = feat["classes"]
    tooth = np.where(cls > 8, cls - 8, cls)
    idx = np.flatnonzero(tooth <= 7)
    if len(idx) < 4:
        return out
    cen, w = feat["centroid"], feat["width"]
    crowd = space = 0.0
    for i, j in zip(idx[:-1], idx[1:]):
        if j != i + 1:
            continue
        d = float(np.linalg.norm(cen[j] - cen[i]))
        crowd += max(0.0, 0.5 * (w[i] + w[j]) - d - 0.3)
        space += max(0.0, float(feat["gap"][i]) - 0.5)
    out["crowding_mm"] = round(crowd, 2)
    out["spacing_mm"] = round(space, 2)
    if len(idx) >= 6:
        x, y = cen[idx, 0], cen[idx, 1]
        s = max(np.abs(x).max(), 1.0)
        u = x / s
        A = np.stack([np.ones_like(u), u, u ** 2, u ** 4], axis=1)
        coef, *_ = np.linalg.lstsq(A, y, rcond=None)
        slope = (coef[1] + 2 * coef[2] * u + 4 * coef[3] * u ** 3) / s
        resid = (y - A @ coef) / np.sqrt(1.0 + slope ** 2)
        out["irregularity_mm"] = round(float(np.sqrt(np.mean(resid ** 2))), 2)
    return out


def summary_row(name: str, jaw: str, res: dict, extra: dict | None = None) -> dict:
    rep = res["report"]
    teeth = sorted(int(t["fdi"]) for t in rep["teeth"])
    confs = [float(t["confidence"]) for t in rep["teeth"]]
    quads = (1, 2) if jaw == "upper" else (3, 4)
    missing = [q * 10 + t for q in quads for t in range(1, 8) if q * 10 + t not in teeth]
    dec = res["decimated"]
    arch = arch_metrics(dec["vertices"], dec["faces"], dec["classes"], dec["probs"])
    num = rep.get("numbering") or {}
    ori = rep.get("orientation") or {}
    tag, visit = scan_tag(name)
    margin = num.get("margin")
    row = {"name": name, "patient": patient_of(name), "jaw": jaw, "tag": tag, "visit": visit,
           "n_teeth": len(teeth), "teeth": " ".join(map(str, teeth)),
           "missing": " ".join(map(str, missing)), "n_missing": len(missing),
           "third_molars": sum(1 for t in teeth if t % 10 == 8),
           "min_conf": round(min(confs), 3) if confs else "",
           "mean_conf": round(float(np.mean(confs)), 3) if confs else "",
           "n_flags": len(rep["flags"]), "flags": " | ".join(rep["flags"]),
           "numbering_margin": round(float(margin), 2) if margin is not None else "",
           "auto_fixes": " | ".join(rep.get("auto_fixes", [])),
           "arch_width_mm": round(float(ori.get("arch_width", 0.0)), 1) if ori.get("arch_width") else "",
           "arch_depth_mm": round(float(ori.get("arch_depth", 0.0)), 1) if ori.get("arch_depth") else "",
           "occlusal_method": ori.get("occlusal_method", ""), "model": rep.get("model", ""),
           "error": ""}
    row.update(arch)
    row.update(extra or {})
    return row


def read_summary(path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _append(path: Path, row: dict) -> None:
    new = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SUMMARY_FIELDS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


def _forget(path: Path) -> None:
    """Delete, or (folders where deleting is not allowed, e.g. a shared or synced folder) empty it."""
    try:
        path.unlink()
    except OSError:
        open(path, "w").close()


def _merge_parts(out: Path) -> None:
    """Fold the per-worker summaries of a (possibly interrupted) parallel run into summary.csv.
    Idempotent: rows whose scan is already in summary.csv are not added again."""
    main = out / "summary.csv"
    for part in sorted(out.glob("summary.part*.csv")):
        have = {r["name"] for r in read_summary(main)}
        for r in read_summary(part):
            if r.get("name") and r["name"] not in have:
                _append(main, r)
                have.add(r["name"])
        _forget(part)


def _worker(args):
    kw, k, threads = args
    import torch

    torch.set_num_threads(max(1, threads))
    tag = f"[w{k}] "
    return prelabel(**kw, workers=1, summary_name=f"summary.part{k}.csv",
                    log=lambda m: print(tag + m, flush=True))


def prelabel(input_dir, checkpoint, out_dir, checkpoint_base=None, device: str = "auto",
             infer_cfg=None, render: bool = True, limit: int | None = None,
             only: set | None = None, retry_errors: bool = False, workers: int = 1,
             summary_name: str = "summary.csv", log=print, dentition: str | None = None,
             dentition_list: dict | None = None) -> list[dict]:
    """Pre-label every scan under ``input_dir``; returns the summary rows written by this run.
    ``workers`` > 1 runs that many processes (each with its own copy of the model; a GPU is
    shared), for large archives: preparing a 1M-face scan is CPU work of several seconds.
    ``dentition`` / ``dentition_list``: the stage declared for every scan / per scan name (G-55); a scan declared
    mixed or primary gets no pre-labels, only a row with ``error`` "refused: ..." (``--retry-errors`` looks at
    it again, e.g. after the list changed)."""
    from .export import export_prediction
    from .infer import ModelChooser, Predictor

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / summary_name
    if summary_name == "summary.csv":
        _merge_parts(out)                       # leftovers of an interrupted parallel run
    old = read_summary(out / "summary.csv") + (read_summary(summary_path)
                                               if summary_name != "summary.csv" else [])
    done = {r["name"] for r in old if not r.get("error") or not retry_errors}
    if retry_errors and summary_name == "summary.csv" and any(r.get("error") for r in old):
        keep = [r for r in old if not r.get("error")]     # drop failed rows, they are redone
        _forget(summary_path)
        open(summary_path, "w").close()
        for r in keep:
            _append(summary_path, r)
    scans = [p for p in find_scans(input_dir) if p.stem not in done and (not only or p.stem in only)]
    if limit:
        scans = scans[:limit]
    if not scans:
        log(f"nothing to do: {len(done)} scans already in {out / 'summary.csv'}")
        return []
    if workers > 1 and len(scans) > 1:
        import multiprocessing as mp
        import os

        n = min(workers, len(scans))
        threads = max(1, (os.cpu_count() or n) // n)
        kw = dict(input_dir=str(input_dir), checkpoint=str(checkpoint), out_dir=str(out),
                  checkpoint_base=str(checkpoint_base) if checkpoint_base else None, device=device,
                  infer_cfg=infer_cfg, render=render, retry_errors=False, dentition=dentition,
                  dentition_list=dentition_list)
        jobs = [({**kw, "only": {p.stem for p in scans[k::n]}}, k, threads) for k in range(n)]
        log(f"{len(scans)} scans, {n} worker processes x {threads} threads")
        with mp.get_context("spawn").Pool(n) as pool:
            parts = pool.map(_worker, jobs, chunksize=1)
        _merge_parts(out)
        return [r for part in parts for r in part]
    intra = Predictor(checkpoint, device=device, cfg=infer_cfg)
    base = Predictor(checkpoint_base, device=device, cfg=infer_cfg) if checkpoint_base else None
    chooser = ModelChooser(intra, base, (Path(checkpoint).stem,
                                         Path(checkpoint_base).stem if checkpoint_base else ""))
    rows = []
    for k, f in enumerate(scans, 1):
        name = f.stem
        t0 = time.time()
        stage = stage_of(name, dentition, dentition_list)
        if stage in NO_NUMBERS:              # G-55: no numbers for a declared child's dentition, not even as a draft
            row = {"name": name, "patient": patient_of(name), "jaw": jaw_from_name(name) or "",
                   "error": REFUSED + refusal_reason(stage), "seconds": 0.0}
            log(f"[{k}/{len(scans)}] {name}: not pre-labelled, declared {stage} dentition (G-55)")
            _append(summary_path, row)
            rows.append(row)
            continue
        try:
            jaw = jaw_from_name(name)
            if jaw is None:
                raise ValueError("jaw unknown from the file name (expected ..._upper / ..._lower)")
            mesh = load_mesh(f)
            res = chooser.predict(mesh.vertices, mesh.faces, jaw, name)
            meta = {"status": "auto", "tool": "alignerseg prelabel", "version": __version__,
                    "model": res["report"].get("model", ""),
                    "created_at": dt.datetime.now().isoformat(timespec="seconds"),
                    "flags": res["report"]["flags"]}
            export_prediction(out, name, mesh.vertices, mesh.faces, res, crowns=False, render=render,
                              meta=meta)
            row = summary_row(name, jaw, res, {"n_faces_raw": len(mesh.faces),
                                               "seconds": round(time.time() - t0, 1)})
            status = "NEEDS REVIEW" if res["report"]["needs_review"] else "ok"
            log(f"[{k}/{len(scans)}] {name}: {row['n_teeth']} teeth, {row['seconds']} s, {status}")
        except Exception as exc:  # noqa: BLE001 - keep going, report at the end
            row = {"name": name, "patient": patient_of(name), "error": f"{type(exc).__name__}: {exc}",
                   "seconds": round(time.time() - t0, 1)}
            log(f"[{k}/{len(scans)}] {name}: ERROR {row['error']}")
        _append(summary_path, row)
        rows.append(row)
    return rows
