"""Pseudo-labels for self-training: a teacher model labels scans that have no tooth labels.

For every imported scan (``unlabeled.import_unlabeled`` -> ``index.csv``, or
``prostho.import_prostho`` -> ``prostho_index.csv`` with the object boxes) the teacher
(``models/teeth3ds_v1.pt``) runs with test-time augmentation (small rotations, every view also
mirrored left-right) and its result becomes training labels only where it can be trusted:

* a vertex whose probability of its final label is below ``conf_min``, or where graph cut and
  network disagree, is left out of the loss (-1, which ``fdi_to_class`` turns into IGNORE);
* a tooth whose mean confidence is below ``tooth_conf_min`` is left out entirely;
* ProsthoObjects3D boxes: scan bodies and healing abutments are no teeth, crowns must carry the
  FDI number of their box (``prostho.apply_object_rules``);
* the scan is used only without numbering or orientation flags (teeth out of arch order, a tooth
  on the wrong side of the midline, a label split across regions, numbering uncertain,
  orientation warnings), with at least ``min_teeth`` teeth, at most ``max_ignored`` of its
  vertices left out, and for ProsthoObjects3D every crown with its number and a box on the mesh.

Unknown jaw (nothing in the file name): the teacher's crowns decide (``jaw_from_widths``: in the
lower jaw the incisors are far narrower than premolars and molars, in the upper jaw they are not).
For scans whose jaw is known the same estimate goes into the summary (``jaw_widths``), which shows
how far it can be trusted.

Every ``holdout_every``-th case is kept out (``holdout.txt``) for the teacher-vs-student comparison.

Output: ``<out>/<case>/<name><ext>`` (link to the scan) + ``<name>.json`` (FDI per vertex, -1 left
out; meta.status "auto", so ``preprocess`` needs ``--include-unreviewed``), ``split.json`` (every
accepted scan in "train"), ``pseudo_summary.csv`` (one row per scan), ``pseudo_report.json``.
An interrupted run continues: scans already in ``pseudo_summary.csv`` are skipped.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

JAWS = ("upper", "lower")
BAD_FLAGS = ("out of arch order", "wrong side of the midline", "fewer than 2 teeth", "label split across",
             "orientation:", "numbering uncertain", "numbering changed")
SUMMARY_FIELDS = ["name", "source", "jaw", "jaw_source", "jaw_widths", "jaw_ratio", "accepted", "reason",
                  "n_teeth", "teeth_left_out", "ignored_pct", "mean_conf", "constructions",
                  "construction_teeth_removed", "crowns", "crowns_ok", "flags", "seconds", "error"]
EVAL_FIELDS = ["name", "source", "jaw", "n_teeth", "mean_conf", "flagged", "geometric_flag",
               "low_conf_teeth", "constructions", "constructions_ok", "crowns", "crowns_ok", "flags",
               "seconds", "error"]
_FIELDS = {"pseudo": SUMMARY_FIELDS, "eval": EVAL_FIELDS}


@dataclass
class PseudoConfig:
    conf_min: float = 0.9          # per vertex: below -> left out of the loss
    tooth_conf_min: float = 0.8    # per tooth (area-weighted mean probability): below -> tooth left out
    min_teeth: int = 8
    max_ignored: float = 0.15      # share of vertices left out above which the scan is not used
    tta: int = 2                   # extra rotated views
    tta_mirror: bool = True        # and every view mirrored left-right
    holdout_every: int = 10        # every n-th case kept out for evaluation (0: none)
    jaw_ratio_min: float = 2.0     # crown widths decide an unknown jaw only this clearly (see report)


# ----------------------------------------------------------------------------------------------
# items: what an import folder holds
# ----------------------------------------------------------------------------------------------

def load_items(import_dir) -> list[dict]:
    """Scans of an import folder: {name, source, jaw, jaw_source, mesh, objects}."""
    d = Path(import_dir)
    if (d / "prostho_index.csv").exists():
        from .prostho import read_index as prostho_index
        return [{"name": r["name"], "source": "prosthoobjects3d", "jaw": r["jaw"], "jaw_source": "metadata",
                 "mesh": str(d / "scans" / f"{r['name']}.stl"), "objects": str(d / "objects" / f"{r['name']}.json")}
                for r in prostho_index(d)]
    if (d / "index.csv").exists():
        from .unlabeled import read_index as unlabeled_index
        return [{"name": r["name"], "source": r["source"], "jaw": r["jaw"], "jaw_source": r["jaw_source"],
                 "mesh": r["mesh"], "objects": ""} for r in unlabeled_index(d)]
    raise FileNotFoundError(f"{d}: neither index.csv (import-unlabeled) nor prostho_index.csv (import-prostho)")


def holdout_names(names, every: int) -> list[str]:
    """Scans of every ``every``-th case (both jaws of a case stay together)."""
    from .splits import patient_of

    names = sorted(set(names))
    cases = sorted({patient_of(n) for n in names})
    keep = set(cases[::every]) if every else set()
    return [n for n in names if patient_of(n) in keep]


# ----------------------------------------------------------------------------------------------
# per scan
# ----------------------------------------------------------------------------------------------

def jaw_from_widths(res: dict, min_teeth: int = 4, min_ratio: float = 2.0, min_diff: float = 0.01) -> dict:
    """Upper or lower from the mesiodistal widths of the teacher's crowns (canonical frame), with a
    free scale: the residual of log(width / typical width) is compared for both jaws.
    {jaw (None if unsure), best (the likelier jaw, also when unsure), ratio (cost of the other jaw /
    cost of the likelier one), costs}."""
    from .numbering import MD_WIDTH_MM, tooth_features

    d = res["decimated"]
    out = {"jaw": None, "best": None, "ratio": None, "costs": None}
    feat = tooth_features(d["vertices"], d["faces"], d["classes"], d["probs"])
    if feat is None:
        return out
    tooth = (np.asarray(feat["classes"]) - 1) % 8 + 1
    keep = tooth <= 7                              # third molars vary too much
    t, w = tooth[keep], np.asarray(feat["width"])[keep]
    if len(t) < min_teeth or not (t <= 2).any() or not (t >= 4).any():
        return out
    cost = {}
    for jaw in JAWS:
        r = np.log(np.maximum(w, 0.5) / MD_WIDTH_MM[jaw][t - 1])
        cost[jaw] = float(np.mean((r - np.median(r)) ** 2))
    best = min(cost, key=cost.get)
    other = "lower" if best == "upper" else "upper"
    ratio = cost[other] / max(cost[best], 1e-4)
    out.update(best=best, ratio=round(float(ratio), 2), costs={k: round(v, 4) for k, v in cost.items()})
    if ratio >= min_ratio and cost[other] - cost[best] >= min_diff:
        out["jaw"] = best
    return out


def accept(labels_out: np.ndarray, info: dict, report: dict, n_teeth: int, cfg: PseudoConfig) -> tuple[bool, str]:
    if info.get("crowns_bad"):
        return False, "crown numbers: " + " ".join(info["crowns_bad"])
    bad = [f for f in report.get("flags", []) if any(b in f for b in BAD_FLAGS)]
    if bad:
        return False, bad[0][:90]
    if n_teeth < cfg.min_teeth:
        return False, f"only {n_teeth} teeth"
    ignored = float((np.asarray(labels_out) == -1).mean())
    if ignored > cfg.max_ignored:
        return False, f"{ignored:.0%} of the vertices uncertain"
    if info.get("boxes_hit") == 0:
        return False, "no box touches the mesh (other coordinate frame?)"
    return True, ""


def _link(src, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    try:
        os.symlink(Path(src).resolve(), dst)
    except OSError:
        shutil.copyfile(src, dst)


def _predict_with_jaw(pred, V, F, item, ratio_min: float = 2.0) -> tuple[dict, str, str, dict]:
    """Teacher result with the right jaw: (res, jaw or '', jaw_source, widths estimate)."""
    jaw = item["jaw"] if item.get("jaw") in JAWS else ""
    res = pred.predict(V, F, jaw or "upper", item["name"])
    guess = jaw_from_widths(res, min_ratio=ratio_min)
    how = item.get("jaw_source", "") if jaw else ""
    if not jaw and guess["jaw"]:
        jaw, how = guess["jaw"], "widths"
        if jaw != "upper":
            res = pred.predict(V, F, jaw, item["name"])
    return res, jaw, how, guess


def pseudo_one(pred, item: dict, out_dir, cfg: PseudoConfig, teacher: str = "") -> dict:
    """One scan: teacher -> pseudo-labels -> accepted or not (written to ``out_dir`` if accepted)."""
    from .io import load_mesh, write_labels_json
    from .prostho import apply_object_rules, vertex_confidence
    from .splits import patient_of

    t0 = time.time()
    row = {"name": item["name"], "source": item.get("source", ""), "jaw": item.get("jaw", ""),
           "jaw_source": item.get("jaw_source", ""), "accepted": 0, "reason": "", "error": ""}
    try:
        mesh = load_mesh(item["mesh"])
        V, F = mesh.vertices, mesh.faces
        res, jaw, how, guess = _predict_with_jaw(pred, V, F, item, cfg.jaw_ratio_min)
        row.update(jaw_widths=guess["best"] or "", jaw_ratio="" if guess["ratio"] is None else guess["ratio"])
        if not jaw:
            row["reason"] = "jaw unknown (file name and crown widths do not tell)"
            raise _Skip
        row.update(jaw=jaw, jaw_source=how)
        rep = res["report"]
        conf = vertex_confidence(res)
        lab = np.asarray(res["labels"], dtype=np.int64)
        base = lab.copy()
        base[conf < cfg.conf_min] = -1
        low = [t["fdi"] for t in rep["teeth"] if t["confidence"] < cfg.tooth_conf_min]
        for code in low:
            base[lab == code] = -1
        info: dict = {"crowns_bad": []}
        if item.get("objects"):
            objs = json.loads(Path(item["objects"]).read_text())["objects"]
            base, info = apply_object_rules(V, lab, conf, objs, conf_min=cfg.conf_min, base=base)
        n_teeth = len({int(c) for c in np.unique(base) if c > 0} | set(low))
        ok, why = accept(base, info, rep, n_teeth, cfg)
        confs = [t["confidence"] for t in rep["teeth"]]
        row.update(accepted=int(ok), reason=why, n_teeth=n_teeth, teeth_left_out=" ".join(map(str, low)),
                   ignored_pct=round(100 * float((base == -1).mean()), 1),
                   mean_conf=round(float(np.mean(confs)), 3) if confs else "",
                   constructions=info.get("constructions", ""),
                   construction_teeth_removed=info.get("construction_teeth_removed", ""),
                   crowns=info.get("crowns", ""), crowns_ok=info.get("crowns_ok", ""),
                   flags=" | ".join(rep["flags"])[:300])
        if ok:
            case = patient_of(item["name"])
            src = Path(item["mesh"])
            dst = Path(out_dir) / case / f"{item['name']}{src.suffix.lower()}"
            _link(src, dst)
            write_labels_json(dst.with_suffix(".json"), base, jaw, case,
                              meta={"status": "auto", "source": f"{item.get('source', '')} pseudo-labels",
                                    "teacher": teacher, "conf_min": cfg.conf_min,
                                    "tooth_conf_min": cfg.tooth_conf_min, "tta": cfg.tta,
                                    "tta_mirror": cfg.tta_mirror, "jaw_source": how, "ignore_code": -1})
    except _Skip:
        pass
    except Exception as exc:  # noqa: BLE001 - one odd scan must not stop the run
        row["error"] = f"{type(exc).__name__}: {exc}"[:300]
    row["seconds"] = round(time.time() - t0, 1)
    return row


class _Skip(Exception):
    pass


def eval_one(pred, item: dict) -> dict:
    """One held-out scan with a model: flags, teeth, confidence (+ ProsthoObjects3D object checks)."""
    from .io import load_mesh
    from .prostho import object_stats

    t0 = time.time()
    row = {"name": item["name"], "source": item.get("source", ""), "jaw": item.get("jaw", ""), "error": ""}
    try:
        mesh = load_mesh(item["mesh"])
        res, jaw, _, _ = _predict_with_jaw(pred, mesh.vertices, mesh.faces, item)
        rep = res["report"]
        confs = [t["confidence"] for t in rep["teeth"]]
        row.update(jaw=jaw or "?", n_teeth=rep["n_teeth"],
                   mean_conf=round(float(np.mean(confs)), 3) if confs else 0.0,
                   flagged=int(bool(rep["flags"])),
                   geometric_flag=int(any(b in f for f in rep["flags"] for b in BAD_FLAGS)),
                   low_conf_teeth=sum(bool(t.get("needs_review")) for t in rep["teeth"]),
                   flags=" | ".join(rep["flags"])[:300])
        if item.get("objects"):
            objs = json.loads(Path(item["objects"]).read_text())["objects"]
            row.update(object_stats(mesh.vertices, res["labels"], objs))
    except Exception as exc:  # noqa: BLE001
        row["error"] = f"{type(exc).__name__}: {exc}"[:300]
    row["seconds"] = round(time.time() - t0, 1)
    return row


# ----------------------------------------------------------------------------------------------
# many scans in parallel (spawned workers, one model each; resumable through part files)
# ----------------------------------------------------------------------------------------------

def _append_row(path: Path, row: dict, fields) -> None:
    new = not path.exists()
    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def _merge_parts(folder: Path, summary: Path, kind: str) -> None:
    for part in sorted(folder.glob(f"{kind}.part*.csv")):
        for r in _read_csv(part):
            _append_row(summary, r, _FIELDS[kind])
        part.unlink()


def _job(args):
    kind, ckpt, device, items, out, cfg, threads, k, part_dir = args
    import torch

    from .infer import InferConfig, Predictor

    torch.set_num_threads(max(1, threads))
    c = PseudoConfig(**cfg)
    icfg = InferConfig(tta=c.tta, tta_mirror=c.tta_mirror) if kind == "pseudo" else InferConfig()
    pred = Predictor(ckpt, device=device, cfg=icfg)
    rows = []
    for j, it in enumerate(items, 1):
        r = pseudo_one(pred, it, out, c, Path(ckpt).name) if kind == "pseudo" else eval_one(pred, it)
        if part_dir:
            _append_row(Path(part_dir) / f"{kind}.part{k}.csv", r, _FIELDS[kind])
        rows.append(r)
        if j % 25 == 0 or j == len(items):
            print(f"[w{k}] {kind} {j}/{len(items)}", flush=True)
    return rows


def _run(kind, checkpoint, items, out, workers, device, cfg: dict, part_dir) -> list[dict]:
    import multiprocessing as mp

    if not items:
        return []
    n = max(1, min(workers, len(items)))
    threads = max(1, (os.cpu_count() or n) // n)
    jobs = [(kind, str(checkpoint), device, items[k::n], str(out or ""), cfg, threads, k, str(part_dir or ""))
            for k in range(n)]
    if n == 1:
        return _job(jobs[0])
    with mp.get_context("spawn").Pool(n) as pool:
        return [r for part in pool.map(_job, jobs, chunksize=1) for r in part]


def _norm_reason(s: str) -> str:
    s = re.sub(r"\(margin [^)]*\)|\d+(\.\d+)?%?", "N", s)
    return re.sub(r"(N[ ,/->]*)+", "N ", s).strip()[:70]


def run_pseudo(import_dir, checkpoint, out_dir, cfg: PseudoConfig | None = None, workers: int = 1,
               device: str = "auto", limit=None, log=print) -> list[dict]:
    from .splits import write_split

    cfg = cfg or PseudoConfig()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    items = load_items(import_dir)
    hold = holdout_names([it["name"] for it in items], cfg.holdout_every)
    (out / "holdout.txt").write_text("\n".join(hold) + ("\n" if hold else ""))
    summary = out / "pseudo_summary.csv"
    _merge_parts(out, summary, "pseudo")                     # an interrupted run
    done = {r["name"] for r in _read_csv(summary)}
    todo = [it for it in items if it["name"] not in set(hold) | done]
    if limit:
        todo = todo[:limit]
    if todo:
        log(f"pseudo-labels: {len(todo)} scans ({len(done)} done before, {len(hold)} held out), "
            f"teacher {Path(checkpoint).name}, tta {cfg.tta}{' + mirror' if cfg.tta_mirror else ''}")
        _run("pseudo", checkpoint, todo, out, workers, device, asdict(cfg), out)
        _merge_parts(out, summary, "pseudo")
    rows = _read_csv(summary)
    accepted = sorted(r["name"] for r in rows if r.get("accepted") == "1")
    write_split(out / "split.json", {"train": accepted, "val": [], "test": []})
    known = [r for r in rows if r.get("jaw_source") not in ("", "widths") and r.get("jaw_widths")
             and r.get("jaw_ratio") not in ("", None)]
    report = {
        "import": str(import_dir), "teacher": str(checkpoint), "config": asdict(cfg),
        "scans": len(rows), "accepted": len(accepted), "held_out": len(hold),
        "errors": sum(bool(r.get("error")) for r in rows),
        "accepted_share": round(len(accepted) / len(rows), 3) if rows else None,
        "reasons": dict(Counter(_norm_reason(r["reason"]) for r in rows if r.get("reason")).most_common(12)),
        "jaw_source": dict(Counter(r.get("jaw_source") or "unknown" for r in rows)),
        # the crown-width jaw estimate against file names / metadata, where both exist: how often it
        # agrees when it is at least this clear (ratio), and how many scans are that clear
        "jaw_widths_check": jaw_check(known),
        "error_examples": [f"{r['name']}: {r['error']}" for r in rows if r.get("error")][:5],
    }
    (out / "pseudo_report.json").write_text(json.dumps(report, indent=1))
    log(f"pseudo-labels: {len(accepted)} of {len(rows)} scans accepted -> {out}")
    return rows


RATIO_STEPS = (1.2, 1.5, 2.0, 3.0, 4.0)


def jaw_check(rows: list[dict]) -> dict:
    """{scans, by_ratio: {t: {n, agree}}} for rows with a known jaw and a widths estimate."""
    out = {"scans": len(rows), "by_ratio": {}}
    for t in RATIO_STEPS:
        sel = [r for r in rows if float(r["jaw_ratio"]) >= t]
        out["by_ratio"][str(t)] = {"n": len(sel), "agree": sum(r["jaw_widths"] == r["jaw"] for r in sel)}
    return out


def ratio_threshold(reports, min_n: int = 30, min_agree: float = 0.99, fallback: float = 3.0) -> float:
    """Smallest ratio at which the widths estimate agreed with the known jaws (>= ``min_agree`` of
    at least ``min_n`` scans) over the given pseudo_report.json files; else ``fallback``."""
    n, agree = Counter(), Counter()
    for rep in reports:
        for t, v in (rep.get("jaw_widths_check") or {}).get("by_ratio", {}).items():
            n[t] += v["n"]
            agree[t] += v["agree"]
    for t in RATIO_STEPS:
        k = str(t)
        if n[k] >= min_n and agree[k] >= min_agree * n[k]:
            return t
    return fallback


def summarize_eval(rows: list[dict]) -> dict:
    ok = [r for r in rows if not r.get("error")]
    n = len(ok)
    f = lambda k: [float(r[k]) for r in ok if r.get(k) not in (None, "")]  # noqa: E731
    s = {"scans": n, "errors": len(rows) - n,
         "geometric_flag_share": round(float(np.mean(f("geometric_flag"))), 4) if n else None,
         "flagged_share": round(float(np.mean(f("flagged"))), 4) if n else None,
         "mean_teeth": round(float(np.mean(f("n_teeth"))), 2) if n else None,
         "mean_conf": round(float(np.mean(f("mean_conf"))), 4) if n else None,
         "low_conf_teeth_per_scan": round(float(np.mean(f("low_conf_teeth"))), 3) if n else None}
    if any(r.get("crowns") not in (None, "") for r in ok):
        tot = {k: int(sum(f(k))) for k in ("constructions", "constructions_ok", "crowns", "crowns_ok")}
        s.update(tot)
        s["constructions_not_teeth"] = (round(tot["constructions_ok"] / tot["constructions"], 4)
                                        if tot["constructions"] else None)
        s["crown_numbers_right"] = round(tot["crowns_ok"] / tot["crowns"], 4) if tot["crowns"] else None
    return s


def eval_holdout(import_dir, checkpoint, names, out_json=None, workers: int = 1, device: str = "auto") -> dict:
    """A model on held-out scans of an import (no labels: flags, teeth, confidence; object checks
    for ProsthoObjects3D)."""
    names = set(names)
    items = [it for it in load_items(import_dir) if it["name"] in names]
    rows = _run("eval", checkpoint, items, None, workers, device, asdict(PseudoConfig()), None)
    s = {"model": str(checkpoint), **summarize_eval(rows)}
    if out_json:
        Path(out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(out_json).write_text(json.dumps({"summary": s, "scans": rows}, indent=1))
    return s
