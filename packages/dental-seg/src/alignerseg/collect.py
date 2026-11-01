"""Batches for the technician, and the corrected labels back into the training data.

``pack``: selection.csv (labelling order) + pre-labels -> batches/batch_NN.zip with
    <name>_segmented.ply   the scan with the model's labels: the labeler opens it directly
    (or, with ``labels_only``, just <name>.json: the technician opens anon_share/<name>.ply
    together with it - a much smaller download)
    tasks.csv, README.txt  what to check on each scan, which scans are test / calibration
Calibration scans get their own batch (batch_00_calib.zip): both technicians label it,
independently.

``collect``: the technician's JSON files (also inside the labeler's ``_labeled.zip``) ->
    out/<ID>/<name>.ply + <name>.json (the layout ``preprocess`` reads), with checks: vertex
    count, jaw, FDI codes, status, teeth in several pieces. Where the pre-labels are known it
    also measures how far the model was from the final labels (mIoU, teeth found with the right
    number, boundary error in mm, share of vertices changed): an evaluation of the model on the
    clinic's scans. It is optimistic - a technician who corrects pre-labels keeps borderline
    model boundaries - so the test scans should be checked by the doctor.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

import numpy as np

from .fdi import PROSTHESIS, class_to_fdi, normalize_jaw
from .geometry import components, unique_edges
from .io import MESH_EXTS, jaw_from_name, load_mesh, read_labels_json
from .splits import patient_of

TASK_FIELDS = ["order", "name", "jaw", "subset", "calib", "check"]
REPORT_FIELDS = ["name", "patient", "jaw", "subset", "calib", "status", "labeler", "minutes",
                 "edited_vertices", "tags", "n_teeth", "teeth", "model_miou", "model_teeth_ok",
                 "model_wrong_numbers", "model_missed", "model_extra", "boundary_mm", "changed_pct",
                 "warnings", "error", "source"]
_STATUS_RANK = {"reviewed": 3, "labeled": 2, "draft": 1, "": 0, "auto": -1}
# meta keys that never travel to the pod: the save date and the labeler's source file name (D-06, IN-25)
_PRIVATE_META = ("saved_at", "source_file")


def effective_status(meta: dict, min_active_seconds_unedited: float | None = None) -> tuple[str, str]:
    """(status used by collect, note). Labeler 1.1 writes 'labeled' for a pre-label that was only opened
    and saved, so such a file is treated as the model's pre-label (CONV-11, D-02): status 'labeled' with
    ``edited_vertices`` = 0 becomes 'auto' unless the technician spent at least
    ``min_active_seconds_unedited`` on it. None (not calibrated yet) downgrades every unedited file.
    A file without ``edited_vertices`` (other tools, older labelers) keeps its status."""
    meta = meta or {}
    status = str(meta.get("status", "") or "")
    ev = meta.get("edited_vertices")
    if status != "labeled" or ev in (None, ""):
        return status, ""
    try:
        edited = int(ev)
    except (TypeError, ValueError):
        return status, ""
    if edited > 0:
        return status, ""
    secs = meta.get("active_seconds")
    if min_active_seconds_unedited is not None and secs not in (None, ""):
        try:
            if float(secs) >= float(min_active_seconds_unedited):
                return status, ""
        except (TypeError, ValueError):
            pass
    return "auto", ("saved as 'labeled' without a single edited vertex: treated as the model's pre-label "
                    "(CONV-11); edit it, or have the clinician mark it 'reviewed'")


def public_copy(d: dict) -> dict:
    """The labels JSON without the meta keys that must not leave the clinic (D-06)."""
    out = dict(d)
    if isinstance(out.get("meta"), dict):
        out["meta"] = {k: v for k, v in out["meta"].items() if k not in _PRIVATE_META}
    return out

README = """Пакет {batch}: {n} скан(и/ів).

1. Відкрийте «Розмітник FDI» (артефакт, яким з вами поділився лікар).
2. Для кожного рядка tasks.csv відкрийте {how}
   Мітки моделі вже на скані: виправляйте лише помилки.
3. У колонці check - на що дивитися насамперед:
   «нумерація сумнівна», «номери змінено» - звірте номери всіх зубів;
   «не знайдено» - модель не знайшла цих зубів: їх справді немає чи модель їх пропустила?
   «мітка розірвана» - у зуба була друга окрема ділянка, її віддано сусідові: перевірте його й сусідів;
   «низька впевненість» - межі або номер цих зубів сумнівні;
   «скупченість», «зуби зміщені з дуги», «проміжки між зубами» - складна дуга: уважно межі між зубами.
4. Межа зуба - по ясенному краю, межа між зубами - по контактному пункту (правила розмітки).
   Наприкінці - «Прибрати острівці» в блоці «Перевірка».
5. Статус «розмічено». Скан, який не годиться (тимчасові зуби, повні брекети, неповна дуга),
   позначте тегом «відкласти».
6. Збережіть результат: «PLY + JSON, zip» (як в інструкції) або лише «Зберегти JSON» - приймаються
   обидва. Усі файли пакета поверніть лікареві однією текою або архівом.

test  - тестовий скан: розмічайте особливо уважно, його перевіряє лікар.
calib - калібрувальний скан: його незалежно розмічають двоє техніків; не дивіться на чужу розмітку
        і впишіть свої ініціали в полі «Хто розмічав».
"""


# ----------------------------------------------------------------------------------------------
# pack
# ----------------------------------------------------------------------------------------------

_LOW = re.compile(r"low confidence on tooth (\d+) \(([\d.]+)\)$")
_SPLIT = re.compile(r"label split across separate regions \(possible duplicate numbering\): \[([\d, ]*)\]$")
_ONLY = re.compile(r"only (\d+) teeth found$")
_UNSURE = re.compile(r"numbering uncertain \(margin [\d.]+\): check$")
_CHANGED = re.compile(r"numbering changed automatically \((.+)\): check$")
_ORDER = re.compile(r"numbering: teeth out of arch order: (.+)$")
_SIDE = re.compile(r"numbering: class (\d+) lies on the wrong side of the midline$")
_WIDTH = re.compile(r"orientation: unusual arch width ([\d.]+) mm")
_CROWD = re.compile(r"crowding ([\d.]+) mm")
_IRREG = re.compile(r"irregularity ([\d.]+) mm")
_SPACE = re.compile(r"spacing ([\d.]+) mm")
_ORIENT_UK = {
    "could not find incisors": "різці не знайдено на осі симетрії: перевірте праву й ліву сторони",
    "occlusal direction uncertain": "напрям оклюзії ненадійний: чи модель не перевернута?",
    "arch is far from symmetric": "дуга дуже несиметрична: перевірте сторони",
}


def _fdi(cls: str, jaw: str) -> str:
    try:
        return str(int(class_to_fdi([int(cls)], jaw)[0]))
    except (ValueError, KeyError):
        return cls


def check_hint(sel: dict, flags: str = "") -> str:
    """The ``check`` column for the technician, in Ukrainian: what to look at first on this scan
    (numbering, teeth not found, split labels, low confidence, a difficult arch). Built from the
    selection row (reasons, missing teeth) and the model's flags; a flag it does not know is
    passed on as it is."""
    jaw = sel.get("jaw", "") or "upper"
    reasons = sel.get("reasons", "") or ""
    first, teeth, rest, unknown = [], [], [], []
    low, split, only = [], [], ""
    for fl in (f.strip() for f in (flags or "").split(" | ")):
        if not fl:
            continue
        if m := _LOW.match(fl):
            low.append((float(m.group(2)), m.group(1)))
        elif m := _SPLIT.match(fl):
            split += [c.strip() for c in m.group(1).split(",") if c.strip()]
        elif m := _ONLY.match(fl):
            only = m.group(1)
        elif _UNSURE.match(fl):
            first.append("нумерація сумнівна: звірте номери")
        elif m := _CHANGED.match(fl):
            first.append(f"номери змінено автоматично ({m.group(1).replace(' -> ', '→')}): перевірте")
        elif m := _ORDER.match(fl):
            pairs = ", ".join("/".join(_fdi(c, jaw) for c in p.split("/")) for p in m.group(1).split(", "))
            first.append(f"номери не по порядку дуги ({pairs}): перевірте")
        elif m := _SIDE.match(fl):
            first.append(f"зуб {_fdi(m.group(1), jaw)} по інший бік від середини: перевірте номер")
        elif fl == "numbering: fewer than 2 teeth found":
            first.append("майже не знайдено зубів")
        elif m := _WIDTH.match(fl):
            first.append(f"незвична ширина дуги {float(m.group(1)):.0f} мм: неповний скан?")
        elif fl.startswith("orientation: "):
            uk = next((v for k, v in _ORIENT_UK.items() if k in fl), None)
            (first if uk else unknown).append(uk or fl)
        else:
            unknown.append(fl)
    missing = (sel.get("missing", "") or "").strip()
    if missing:
        teeth.append(f"не знайдено {missing}" + (f" (усього {only} зубів)" if only else ""))
    elif only:
        teeth.append(f"знайдено лише {only} зубів")
    if split:
        teeth.append("мітка розірвана: " + ", ".join(dict.fromkeys(split)))
    if low:
        teeth.append("низька впевненість: " + ", ".join(dict.fromkeys(sorted((c for _, c in low), key=int))))
    # the selection's measures are approximate (they rank scans): words for the technician, no millimetres
    crowd, irreg = _CROWD.search(reasons), _IRREG.search(reasons)
    if crowd or irreg:
        rest.append("скупченість" if crowd and float(crowd.group(1)) >= 1.0 else "зуби зміщені з дуги")
    if _SPACE.search(reasons) and not missing:
        rest.append("проміжки між зубами")
    if "third molars" in reasons:
        rest.append("є треті моляри")
    return "; ".join(first + teeth + rest + unknown)[:400]


def pack_batches(selection_rows: list[dict], prelabel_dir, out_dir, batch_size: int = 20,
                 labels_only: bool = False, subsets=("train", "test")) -> list[dict]:
    """Write batch zips; returns one row per scan (batch, name, ...), also saved as index.csv."""
    from .prelabel import read_summary

    pre = Path(prelabel_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = pre / "summary.csv"
    flags_of = {r["name"]: r.get("flags", "") for r in read_summary(summary)} if summary.exists() else {}
    rows = [r for r in selection_rows if r.get("subset") in subsets]
    rows.sort(key=lambda r: int(r["order"]) if str(r.get("order", "")).isdigit() else 10 ** 9)
    calib = [r for r in rows if r.get("calib")]
    rest = [r for r in rows if not r.get("calib")]
    groups = ([("00_calib", calib)] if calib else []) + [
        (f"{k + 1:02d}", rest[i:i + batch_size]) for k, i in enumerate(range(0, len(rest), batch_size))]
    index = []
    for bname, members in groups:
        zpath = out / f"batch_{bname}.zip"
        tasks = []
        with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for r in members:
                name = r["name"]
                src = pre / (f"{name}.json" if labels_only else f"{name}_segmented.ply")
                if not src.exists():
                    raise FileNotFoundError(f"{src}: run 'prelabel' for {name} first")
                z.write(src, src.name)
                tasks.append({"order": r.get("order", ""), "name": name, "jaw": r.get("jaw", ""),
                              "subset": r.get("subset", ""), "calib": r.get("calib", ""),
                              "check": check_hint(r, flags_of.get(name, ""))})
                index.append({"batch": bname, **tasks[-1]})
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=TASK_FIELDS)
            w.writeheader()
            w.writerows(tasks)
            z.writestr("tasks.csv", buf.getvalue().encode("utf-8-sig"))
            how = ("anon_share/<name>.ply разом із <name>.json з цього пакета (виділіть обидва файли)."
                   if labels_only else "<name>_segmented.ply з цього пакета.")
            z.writestr("README.txt", README.format(batch=bname, n=len(members), how=how).encode("utf-8"))
    with open(out / "index.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["batch"] + TASK_FIELDS)
        w.writeheader()
        w.writerows(index)
    return index


# ----------------------------------------------------------------------------------------------
# collect
# ----------------------------------------------------------------------------------------------

def _base(stem: str) -> str:
    for suf in ("_labeled", "_segmented"):
        if stem.endswith(suf):
            return stem[: -len(suf)]
    return stem


def iter_returned(src):
    """(scan name, parsed JSON, where it came from) for every labels JSON under ``src``."""
    src = Path(src)
    files = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file())
    for p in files:
        if p.name.startswith(".") or "__MACOSX" in p.parts:
            continue
        ext = p.suffix.lower()
        items = []
        if ext == ".json":
            items = [(p.stem, p.read_bytes(), str(p))]
        elif ext == ".zip":
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if n.lower().endswith(".json") and "__MACOSX" not in n and not Path(n).name.startswith("."):
                        items.append((Path(n).stem, z.read(n), f"{p}::{n}"))
        for stem, data, origin in items:
            if stem.endswith("_report") or stem in ("summary",):
                continue
            try:
                d = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(d, dict) and isinstance(d.get("labels"), list):
                yield _base(stem), d, origin


def _codes_check(labels: np.ndarray, jaw: str) -> tuple[list[str], list[str]]:
    quads = (1, 2) if jaw == "upper" else (3, 4)
    other = (3, 4) if jaw == "upper" else (1, 2)
    errors, warnings = [], []
    codes = sorted(int(c) for c in np.unique(labels) if c not in (0, PROSTHESIS))
    wrong_jaw = [c for c in codes if c // 10 in other and 1 <= c % 10 <= 8]
    deciduous = [c for c in codes if 5 <= c // 10 <= 8 and 1 <= c % 10 <= 5]
    bad = [c for c in codes if not ((c // 10 in quads + other and 1 <= c % 10 <= 8) or c in deciduous)]
    if wrong_jaw:
        errors.append(f"teeth of the other jaw: {wrong_jaw}")
    if bad:
        errors.append(f"not FDI codes: {bad}")
    if deciduous:
        warnings.append(f"deciduous teeth {deciduous}: tag 'deferred'?")
    return errors, warnings


def _pieces(F: np.ndarray, labels: np.ndarray, n_vertices: int) -> list[str]:
    """Teeth whose label is in several separate pieces (beyond a few stray vertices)."""
    e = unique_edges(F)
    same = labels[e[:, 0]] == labels[e[:, 1]]
    lab = components(n_vertices, e[same])
    out = []
    for c in np.unique(labels):
        if c in (0, PROSTHESIS):          # a construction may well be in several pieces (clasps)
            continue
        sizes = np.bincount(lab[labels == c])
        sizes = np.sort(sizes[sizes > 0])[::-1]
        if len(sizes) > 1 and sizes[1] >= max(30, 0.02 * sizes[0]):
            out.append(f"{int(c)} in {int((sizes >= max(30, 0.02 * sizes[0])).sum())} pieces")
    return out


def model_agreement(V, F, final: np.ndarray, model: np.ndarray) -> dict:
    from .evaluate import score_scan

    s = score_scan(V, F, final, model)
    wrong = []
    for c in sorted(int(x) for x in np.unique(final) if x not in (0, PROSTHESIS)):
        m = model[final == c]
        vals, cnt = np.unique(m, return_counts=True)
        top = int(vals[np.argmax(cnt)])
        if top not in (0, c) and cnt.max() >= 0.5 * len(m):
            wrong.append(f"{top}->{c}")
    return {"model_miou": round(s["miou"], 4),
            "model_teeth_ok": round(s["tooth_identification"], 4) if np.isfinite(s["tooth_identification"]) else "",
            "model_wrong_numbers": " ".join(wrong), "model_missed": s["missed"], "model_extra": s["extra"],
            "boundary_mm": round(s["boundary_assd_mm"], 3) if np.isfinite(s["boundary_assd_mm"]) else "",
            "changed_pct": round(100.0 * float(np.mean(final != model)), 2)}


def _find_mesh(anon: Path, name: str) -> Path | None:
    for ext in MESH_EXTS:
        p = anon / f"{name}{ext}"
        if p.exists():
            return p
    hits = [p for p in anon.rglob(f"{name}.*") if p.suffix.lower() in MESH_EXTS]
    return hits[0] if hits else None


def _batch_of(origin: str, returned) -> str:
    """Which delivery a returned file came from: its zip, or its first folder under ``returned``."""
    container = str(origin).split("::", 1)[0]
    p, root = Path(container), Path(returned)
    if p.suffix.lower() == ".zip":
        return p.stem
    try:
        rel = p.relative_to(root)
    except ValueError:
        return p.parent.name or "-"
    return rel.parts[0] if len(rel.parts) > 1 else (root.stem or "-")


def doctor_review_sample(unedited: list[dict], per_batch: int = 3) -> list[dict]:
    """G-23: of the unedited training files (treated as pre-labels by CONV-11), up to ``per_batch`` per delivery
    go to the doctor to check the technician; test scans are all reviewed anyway and are not sampled. The
    choice is deterministic (sha1 of the name) so that a re-run picks the same files."""
    import hashlib

    by = {}
    for r in unedited:
        if r.get("subset") in ("test", "held_out"):
            continue
        by.setdefault(r["batch"], []).append(r)
    out = []
    for b in sorted(by):
        rows = sorted(by[b], key=lambda r: hashlib.sha1(r["name"].encode()).hexdigest())
        out += rows[:per_batch]
    return out


def collect_labels(returned, anon_dir, out_dir, prelabel_dir=None, selection_rows=None,
                   report_dir=None, log=print, min_active_seconds_unedited: float | None = None,
                   review_per_batch: int = 3) -> list[dict]:
    """Collect returned labels into ``out_dir``; writes collect_report.csv / collect_summary.md
    into ``report_dir`` (default: ``out_dir``) and returns the report rows.

    Unedited 'labeled' files count as model pre-labels (``effective_status``, CONV-11); the save date
    and source file name are stripped from every JSON written to ``out_dir`` (D-06)."""
    from .evaluate import score_scan

    anon, out = Path(anon_dir), Path(out_dir)
    rep_dir = Path(report_dir) if report_dir else out
    out.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)
    sel = {r["name"]: r for r in (selection_rows or [])}
    subs: dict[str, list] = {}
    notes = {}
    for name, d, origin in iter_returned(returned):
        st, note = effective_status(d.get("meta") or {}, min_active_seconds_unedited)
        if note:
            d = dict(d, meta=dict(d.get("meta") or {}, status=st))
            notes[id(d)] = note
        subs.setdefault(name, []).append((d, origin))
    rows, calib_pairs, extra_rows, unedited = [], [], [], []
    for name in sorted(subs):
        # several submissions: calibration pairs (two labellers) or re-saves (keep the newest)
        cands = sorted(subs[name], key=lambda t: (_STATUS_RANK.get(str((t[0].get("meta") or {}).get("status", "")), 0),
                                                  str((t[0].get("meta") or {}).get("saved_at", ""))), reverse=True)
        d, origin = cands[0]
        meta = d.get("meta") or {}
        row = {"name": name, "patient": patient_of(name), "subset": sel.get(name, {}).get("subset", ""),
               "calib": sel.get(name, {}).get("calib", ""), "status": str(meta.get("status", "")),
               "labeler": str(meta.get("labeler", "")), "source": origin, "error": "", "warnings": ""}
        if meta.get("active_seconds") not in (None, ""):
            row["minutes"] = round(float(meta["active_seconds"]) / 60.0, 1)
        row["edited_vertices"] = meta.get("edited_vertices", "")
        row["tags"] = " ".join(d.get("tags", []) if isinstance(d.get("tags"), list) else [])
        warnings = []
        try:
            jaw = normalize_jaw(d.get("jaw") or jaw_from_name(name) or "")
        except ValueError:
            jaw = jaw_from_name(name)
        row["jaw"] = jaw or ""
        mesh_path = _find_mesh(anon, name)
        if row["status"] == "auto":
            row["error"] = notes.get(id(d)) or "this is the model's pre-label (status 'auto'), not a technician's file"
            if id(d) in notes:
                unedited.append({"name": name, "batch": _batch_of(origin, returned), "subset": row["subset"],
                                 "labeler": row["labeler"]})
        elif jaw is None:
            row["error"] = "jaw unknown"
        elif jaw_from_name(name) and jaw_from_name(name) != jaw:
            row["error"] = f"JSON says {jaw}, the file name says {jaw_from_name(name)}"
        elif mesh_path is None:
            row["error"] = f"{name}: mesh not found in {anon}"
        if row["error"]:
            log(f"[x] {name}: {row['error']}")
            rows.append(row)
            continue
        mesh = load_mesh(mesh_path)
        labels = np.asarray(d["labels"], dtype=np.int64)
        if len(labels) != len(mesh.vertices):
            row["error"] = (f"{len(labels)} labels for {len(mesh.vertices)} vertices: the JSON belongs "
                            "to another mesh")
            log(f"[x] {name}: {row['error']}")
            rows.append(row)
            continue
        errors, w = _codes_check(labels, jaw)
        warnings += w + _pieces(mesh.faces, labels, len(mesh.vertices))
        if row["status"] == "draft":
            warnings.append("status 'draft': not used for training until saved as labeled")
        teeth = sorted(int(c) for c in np.unique(labels) if c not in (0, PROSTHESIS))
        row.update(n_teeth=len(teeth), teeth=" ".join(map(str, teeth)))
        n_pros = int((labels == PROSTHESIS).sum())
        if n_pros:
            warnings.append(f"construction (99) on {100.0 * n_pros / len(labels):.1f}% of the scan: "
                            "left out of training and scoring")
        if errors:
            row["error"] = "; ".join(errors)
            row["warnings"] = "; ".join(warnings)
            log(f"[x] {name}: {row['error']}")
            rows.append(row)
            continue
        # model vs. final
        if prelabel_dir:
            pj = Path(prelabel_dir) / f"{name}.json"
            if pj.exists():
                model = read_labels_json(pj)["labels"]
                if len(model) == len(labels):
                    row.update(model_agreement(mesh.vertices, mesh.faces, labels, model))
        # calibration: another labeller's version of the same scan
        others = [(o, src) for o, src in cands[1:]
                  if str((o.get("meta") or {}).get("labeler", "")) != row["labeler"]
                  and _STATUS_RANK.get(str((o.get("meta") or {}).get("status", "")), 0) >= 2
                  and len(o.get("labels", [])) == len(labels)]
        for o, src in others[:1]:
            om = o.get("meta") or {}
            extra_rows.append({"labeler": str(om.get("labeler", "")),
                               "minutes": round(float(om["active_seconds"]) / 60.0, 1)
                               if om.get("active_seconds") not in (None, "") else ""})
            s = score_scan(mesh.vertices, mesh.faces, labels, np.asarray(o["labels"], dtype=np.int64))
            calib_pairs.append({"name": name, "a": row["labeler"], "b": str(o["meta"].get("labeler", "")),
                                "miou": s["miou"], "boundary_mm": s["boundary_assd_mm"],
                                "tooth_identification": s["tooth_identification"]})
            extra = out / "_second_labels"
            extra.mkdir(exist_ok=True)
            (extra / f"{name}__{calib_pairs[-1]['b'] or 'b'}.json").write_text(json.dumps(public_copy(o)))
        # into the training layout
        dst = out / patient_of(name)
        dst.mkdir(parents=True, exist_ok=True)
        target = dst / f"{name}{mesh_path.suffix.lower()}"
        if not target.exists():
            try:
                os.link(mesh_path, target)        # same disk: no second copy of the scan
            except OSError:
                shutil.copyfile(mesh_path, target)
        (dst / f"{name}.json").write_text(json.dumps(public_copy(d)))
        row["warnings"] = "; ".join(warnings)
        log(f"[ok] {name}: {row['status'] or 'no status'}, {len(teeth)} teeth"
            + (f", model mIoU {row['model_miou']:.3f}" if "model_miou" in row else ""))
        rows.append(row)
    _write_report(rep_dir, rows, calib_pairs, sel, extra_rows)
    sample = doctor_review_sample(unedited, review_per_batch)
    with open(rep_dir / "doctor_review_sample.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "batch", "labeler"], extrasaction="ignore")
        w.writeheader()
        w.writerows(sample)
    if unedited:
        n_test = sum(1 for r in unedited if r.get("subset") in ("test", "held_out"))
        with open(rep_dir / "collect_summary.md", "a", encoding="utf-8") as fh:
            fh.write(f"\n## Збережені без правок ({len(unedited)})\n\n"
                     f"У навчання не йдуть (CONV-11). Лікарю на перевірку техніка: {len(sample)} "
                     f"(до {review_per_batch} з кожного пакета, `doctor_review_sample.csv`); тестові ({n_test}) "
                     "лікар переглядає всі. Решта чекає калібрування порогу активного часу.\n")
        log(f"[i] unedited files: {len(unedited)}; doctor's sample: {len(sample)} (doctor_review_sample.csv)")
    if sel:   # the training upload carries its own test list (split --test-list)
        test_p = sorted({r.get("patient") or patient_of(n) for n, r in sel.items()
                         if r.get("subset") in ("test", "held_out")})
        (out / "test_patients.txt").write_text("\n".join(test_p) + ("\n" if test_p else ""))
    return rows


def zip_folder(folder, zip_path=None) -> Path:
    """One archive of the collected data for the pod (meshes are stored as they are)."""
    folder = Path(folder)
    zp = Path(zip_path) if zip_path else folder.with_suffix(".zip")
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file() and not p.name.startswith("."):
                z.write(p, Path(folder.name) / p.relative_to(folder))
    return zp


def _write_report(rep_dir: Path, rows: list[dict], calib_pairs: list[dict], sel: dict,
                  extra_rows: list[dict] | None = None) -> None:
    extra_rows = extra_rows or []
    with open(rep_dir / "collect_report.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=REPORT_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    ok = [r for r in rows if not r.get("error")]
    lines = ["# Прийом розмітки", "",
             f"Прийнято сканів: {len(ok)}; з помилками: {len(rows) - len(ok)}.", ""]
    st = {}
    for r in ok:
        st[r.get("status") or "-"] = st.get(r.get("status") or "-", 0) + 1
    lines += ["| Статус | Сканів |", "| --- | --- |"] + [f"| {k} | {v} |" for k, v in sorted(st.items())] + [""]
    by_lab = {}
    for r in ok + [c for c in extra_rows]:
        by_lab.setdefault(r.get("labeler") or "-", []).append(r)
    lines += ["| Хто розмічав | Сканів | Медіана, хв |", "| --- | --- | --- |"]
    for k, v in sorted(by_lab.items()):
        mins = [float(r["minutes"]) for r in v if r.get("minutes") not in (None, "")]
        lines.append(f"| {k} | {len(v)} | {np.median(mins):.0f} |" if mins else f"| {k} | {len(v)} | - |")
    scored = [r for r in ok if r.get("model_miou") not in (None, "")]
    if scored:
        def block(title, rs):
            if not rs:
                return []
            mi = np.mean([float(r["model_miou"]) for r in rs])
            all_ok = np.mean([1.0 if float(r.get("model_teeth_ok") or 0) >= 1.0 and not r.get("model_wrong_numbers")
                              else 0.0 for r in rs])
            bd = [float(r["boundary_mm"]) for r in rs if r.get("boundary_mm") not in (None, "")]
            ch = np.mean([float(r["changed_pct"]) for r in rs])
            return [f"| {title} | {len(rs)} | {mi:.3f} | {100 * all_ok:.0f}% | "
                    f"{np.mean(bd):.2f} | {ch:.1f}% |" if bd else
                    f"| {title} | {len(rs)} | {mi:.3f} | {100 * all_ok:.0f}% | - | {ch:.1f}% |"]
        lines += ["", "## Наскільки модель помилялася (попередня розмітка проти виправленої)", "",
                  "| Скани | Кількість | mIoU | Усі зуби з правильним номером | Межа, мм | Змінено вершин |",
                  "| --- | --- | --- | --- | --- | --- |"]
        lines += block("усі", scored)
        lines += block("тест", [r for r in scored if r.get("subset") == "test"])
        lines += block("навчальні", [r for r in scored if r.get("subset") == "train"])
        lines += ["", "Оцінка оптимістична: технік виправляє попередню розмітку і залишає прийнятні межі "
                  "моделі. Тестові скани має переглянути лікар.", ""]
        worst = [r for r in sorted(scored, key=lambda r: float(r["model_miou"]))
                 if float(r["model_miou"]) < 0.995 or r.get("model_wrong_numbers")][:10]
        lines += ["Найбільші виправлення:", ""] if worst else ["Помітних виправлень немає."]
        for r in worst:
            lines.append(f"- {r['name']}: mIoU {float(r['model_miou']):.3f}"
                         + (f", номери {r['model_wrong_numbers']}" if r.get("model_wrong_numbers") else "")
                         + (f", пропущено {r['model_missed']}" if r.get("model_missed") else ""))
    if calib_pairs:
        lines += ["", "## Узгодженість техніків (калібрування)", "",
                  "| Скан | Техніки | mIoU | Межа, мм |", "| --- | --- | --- | --- |"]
        for c in calib_pairs:
            lines.append(f"| {c['name']} | {c['a']} / {c['b']} | {c['miou']:.3f} | {c['boundary_mm']:.2f} |")
        bd = [c["boundary_mm"] for c in calib_pairs if np.isfinite(c["boundary_mm"])]
        if bd:
            lines += ["", f"Середнє розходження меж між техніками: {np.mean(bd):.2f} мм. Поріг для моделі "
                      "(ASSD) не варто ставити нижче за нього."]
        with open(rep_dir / "calibration.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["name", "a", "b", "miou", "boundary_mm", "tooth_identification"])
            w.writeheader()
            w.writerows(calib_pairs)
    if sel:
        got = {r["name"] for r in ok}
        missing = [n for n, r in sel.items() if r.get("subset") in ("train", "test") and n not in got]
        lines += ["", f"Ще не повернуто з відібраних: {len(missing)}."]
    bad = [r for r in rows if r.get("error")]
    if bad:
        lines += ["", "## Не прийнято", ""] + [f"- {r['name']}: {r['error']}" for r in bad[:50]]
    (rep_dir / "collect_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
