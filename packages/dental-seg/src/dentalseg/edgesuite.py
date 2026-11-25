"""Edge-case suite (brief §6, the EC rows of ``docs/requirements/edge_cases.csv``; Phase 2, stage 0).

A *case* is a scan with the behaviour the product owes on it: a real scan of a frozen slice (missing teeth, third
molars, crowding, the CONV-05 frame failures), or a transformed copy of a real scan (wrong units, mirrored, jaw
name swapped, resampled, cropped to a partial scan, fuzzed with mesh defects, turned into an impression). The
runner puts every case through the dental-seg pipeline (``pipeline.predict_scan``: the document is what a user
gets) and classifies the outcome:

* ``pass`` - the required behaviour;
* ``fail_flagged`` - wrong, but the document sends it to review (a flag of severity review or refuse);
* ``fail_silent`` - wrong without such a flag; a crash counts here too (a crash is not a flag).

Every EC row is then scored against its acceptance in the catalogue: at least ``n_min`` cases, at most
``k_silent`` silent failures and ``k_any`` failures in all. Fewer cases than ``n_min`` -> "unscored", never
"pass". Rows scored by another threshold (``k_silent`` empty, e.g. EC-27, EC-33) say so.

Correctness of numbering is judged per tooth (the T-03 reading of G-31): every ground-truth tooth's vertices
must carry its code by majority, and no predicted tooth may lack a ground-truth tooth (an extra tooth is an
error). Generated case ids are letters and digits (D-26), never derived from patient data.
"""

from __future__ import annotations

import csv
import json
import traceback
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

CATALOGUE = Path(__file__).parent / "data" / "edge_cases.json"
REVIEW = {"review", "refuse"}
JAW_FLAGS = {"jaw_label_conflict", "jaw_label_unverified"}
NUMBERING_FLAGS = {"numbering_uncertain", "possibly_mirrored", "orientation_uncertain", "jaw_label_conflict",
                   "jaw_label_unverified"}
IMPRESSION_CODES = {"impression_suspected"}           # none produced yet: an impression can only be flagged
UNITS_REFUSAL = {"unusual_arch_size"}
OUTCOMES = ("pass", "fail_flagged", "fail_silent")


def load_catalogue() -> dict:
    rows = json.loads(CATALOGUE.read_text(encoding="utf-8"))["rows"]
    return {r["id"]: r for r in rows}


# ----------------------------------------------------------------------------------------------- data
@dataclass
class Scan:
    name: str
    jaw: str
    V: np.ndarray                       # mm
    F: np.ndarray
    gt: np.ndarray | None = None        # per-vertex FDI codes (0 = gingiva), when known


@dataclass
class Case:
    ec: str
    kind: str
    base: str
    case_id: str                        # scan id of the generated mesh: letters, digits, _upper/_lower
    V: np.ndarray
    F: np.ndarray
    gt: np.ndarray | None = None        # expected per-vertex codes on this mesh (None: compared with the base run)
    info: dict = field(default_factory=dict)
    units: str = "auto"
    vertex_of_base: np.ndarray | None = None   # base vertex index of each vertex of this mesh (-1: added)


def mirror_fdi(codes):
    """FDI codes of the mirror image: quadrant 1 <-> 2, 3 <-> 4 (5 <-> 6, 7 <-> 8 for primary teeth)."""
    c = np.asarray(codes).copy()
    q, n = c // 10, c % 10
    swap = {1: 2, 2: 1, 3: 4, 4: 3, 5: 6, 6: 5, 7: 8, 8: 7}
    tooth = (c >= 11) & (c <= 88) & (n >= 1)
    out = c.copy()
    out[tooth] = np.vectorize(lambda a: swap.get(a, a))(q[tooth]) * 10 + n[tooth]
    return out


def _other(jaw: str) -> str:
    return "lower" if jaw == "upper" else "upper"


def _cid(ec: str, kind: str, i: int, jaw: str) -> str:
    return f"EC{ec.split('-')[1]}{kind.upper()}{i:04d}_{jaw}"


# ----------------------------------------------------------------------------------------------- generators
def gen_units(base: Scan, i: int = 0) -> list[Case]:
    """EC-24 / T-13: the same arch stored in cm, inches, metres and micrometres (coordinates divided accordingly)."""
    out = []
    for k, (unit, f) in enumerate((("cm", 10.0), ("inch", 25.4), ("m", 1000.0), ("um", 0.001))):
        out.append(Case("EC-24", "units", base.name, _cid("EC-24", f"U{unit[:2]}", 10 * i + k, base.jaw),
                        base.V / f, base.F, base.gt, {"unit": unit, "scale_to_mm": f},
                        vertex_of_base=np.arange(len(base.V))))
    return out


def gen_mirror(base: Scan, i: int = 0) -> list[Case]:
    """EC-24: the mirror image (x -> -x, faces re-wound); the expected numbering is the mirrored one."""
    gt = None if base.gt is None else mirror_fdi(base.gt)
    return [Case("EC-24", "mirror", base.name, _cid("EC-24", "MIR", i, base.jaw), base.V * np.array([-1.0, 1.0, 1.0]),
                 base.F[:, [0, 2, 1]], gt, {}, vertex_of_base=np.arange(len(base.V)))]


def gen_jaw_swap(base: Scan, i: int = 0) -> list[Case]:
    """EC-24: the scan named as the other jaw; a flag (conflict or unverified) is owed."""
    return [Case("EC-24", "jaw_swap", base.name, _cid("EC-24", "JAW", i, _other(base.jaw)), base.V, base.F, None,
                 {"true_jaw": base.jaw}, vertex_of_base=np.arange(len(base.V)))]


def subdivide(V, F):
    """Midpoint subdivision: every face -> 4; original vertices keep their indices, edge midpoints follow."""
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    uniq, inv = np.unique(e, axis=0, return_inverse=True)
    mid = len(V) + inv.reshape(3, -1).T                      # (nF, 3): midpoint of edges 01, 12, 20
    V2 = np.concatenate([V, 0.5 * (V[uniq[:, 0]] + V[uniq[:, 1]])])
    a, b, c = F[:, 0], F[:, 1], F[:, 2]
    m01, m12, m20 = mid[:, 0], mid[:, 1], mid[:, 2]
    F2 = np.concatenate([np.stack([a, m01, m20], 1), np.stack([m01, b, m12], 1), np.stack([m20, m12, c], 1),
                         np.stack([m01, m12, m20], 1)])
    of = np.concatenate([np.arange(len(V)), -np.ones(len(uniq), np.int64)])
    return V2, F2, of


def gen_density(base: Scan, i: int = 0, decimate_to: int = 40_000) -> list[Case]:
    """EC-25: the same scan subdivided (x4 faces) and decimated (under 50 k faces)."""
    from alignerseg.preprocess import decimate

    out = []
    V2, F2, of = subdivide(base.V, base.F)
    gt2 = None
    if base.gt is not None:                                  # a midpoint takes the label both ends share, else 0
        gt2 = np.concatenate([base.gt, np.zeros(len(V2) - len(base.V), base.gt.dtype)])
    out.append(Case("EC-25", "subdivide", base.name, _cid("EC-25", "SUB", i, base.jaw), V2, F2, gt2,
                    {"faces": int(len(F2))}, vertex_of_base=of))
    if len(base.F) > decimate_to:
        Vd, Fd = decimate(base.V, base.F, decimate_to)[:2]
        out.append(Case("EC-25", "decimate", base.name, _cid("EC-25", "DEC", i, base.jaw), Vd, Fd, None,
                        {"faces": int(len(Fd))}, vertex_of_base=None))
    return out


def _canonical(V, F):
    from alignerseg.canonical import estimate_frame

    return estimate_frame(V, F).apply(V)


def _keep_faces(V, F, gt, keep_face):
    used = np.unique(F[keep_face])
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[F[keep_face]], (None if gt is None else gt[used]), used


def gen_crop(base: Scan, i: int = 0) -> list[Case]:
    """EC-18: partial scans - one side with the incisors, the anterior segment, distal molars cut off - cut in the
    estimated canonical frame (a wrong frame makes an odd crop, which is still a valid partial scan)."""
    Vc = _canonical(base.V, base.F)
    bary = Vc[base.F].mean(1)
    y_top = np.percentile(Vc[:, 1], 99)
    crops = {"QUA": bary[:, 0] >= -4.0,                       # one side + the central incisors
             "ANT": bary[:, 1] >= y_top - 22.0,               # canine to canine, roughly
             "DIS": bary[:, 1] >= np.percentile(Vc[:, 1], 25)}  # the distal quarter cut off
    out = []
    for k, (code, keep) in enumerate(crops.items()):
        if keep.sum() < 20_000:                               # the pipeline refuses fewer faces (D-13)
            continue
        V2, F2, gt2, used = _keep_faces(base.V, base.F, base.gt, keep)
        out.append(Case("EC-18", "crop", base.name, _cid("EC-18", code, 10 * i + k, base.jaw), V2, F2, gt2,
                        {"crop": code, "faces": int(len(F2))}, vertex_of_base=used))
    return out


def gen_fuzz(base: Scan, rng: np.random.Generator, i: int = 0) -> list[Case]:
    """EC-23: holes, a double surface, a flipped patch, floating debris, a non-manifold fin. Original vertices keep
    their indices (added ones are appended), so the index contract can be checked."""
    V, F = base.V, base.F
    bary = V[F].mean(1)
    n = len(V)
    out = []

    def patch(r):
        c = bary[rng.integers(len(F))]
        return np.linalg.norm(bary - c, axis=1) < r

    def add(kind, V2, F2, info):
        of = np.concatenate([np.arange(n), -np.ones(len(V2) - n, np.int64)])
        gt2 = None if base.gt is None else np.concatenate([base.gt, np.zeros(len(V2) - n, base.gt.dtype)])
        out.append(Case("EC-23", kind, base.name, _cid("EC-23", kind[:3], 10 * i + len(out), base.jaw),
                        V2, F2, gt2, info, vertex_of_base=of))

    holes = np.zeros(len(F), bool)
    for _ in range(3):
        holes |= patch(rng.uniform(1.0, 2.5))
    add("holes", V, F[~holes], {"faces_removed": int(holes.sum())})            # vertices kept, now unreferenced
    p = patch(3.0)
    shift = 0.02 * np.array([0.0, 0.0, 1.0])
    used = np.unique(F[p])
    remap = np.full(n, -1, np.int64)
    remap[used] = n + np.arange(len(used))
    add("double", np.concatenate([V, V[used] + shift]), np.concatenate([F, remap[F[p]]]),
        {"faces_duplicated": int(p.sum())})
    p = patch(3.0)
    F3 = F.copy()
    F3[p] = F3[p][:, [0, 2, 1]]
    add("flipped", V, F3, {"faces_flipped": int(p.sum())})
    c = V.mean(0) + np.array([0.0, 0.0, 15.0])                # a small closed blob above the arch
    t = np.array([[0, 0, 1], [0.943, 0, -0.333], [-0.471, 0.816, -0.333], [-0.471, -0.816, -0.333]]) * 1.5 + c
    add("debris", np.concatenate([V, t]), np.concatenate([F, n + np.array([[0, 1, 2], [0, 2, 3], [0, 3, 1], [1, 3, 2]])]),
        {"debris_faces": 4})
    f0 = F[rng.integers(len(F))]                              # a third face on an existing edge
    tip = V[f0[:2]].mean(0) + np.array([0.0, 0.0, 0.8])
    add("fin", np.concatenate([V, tip[None]]), np.concatenate([F, [[f0[0], f0[1], n]]]), {"fin_edge": [int(f0[0]), int(f0[1])]})
    return out


def gen_impression(base: Scan, i: int = 0) -> list[Case]:
    """EC-20: the negative of the arch - the same surface with every normal inverted."""
    return [Case("EC-20", "impression", base.name, _cid("EC-20", "IMP", i, base.jaw), base.V, base.F[:, [0, 2, 1]],
                 None, {}, vertex_of_base=np.arange(len(base.V)))]


def slice_cases(ec: str, scans: list[Scan], kind: str) -> list[Case]:
    """Real scans of a frozen slice, unchanged, judged against their ground truth."""
    return [Case(ec, kind, s.name, s.name, s.V, s.F, s.gt, {"slice": kind}, vertex_of_base=np.arange(len(s.V)))
            for s in scans if s.gt is not None]


# ----------------------------------------------------------------------------------------------- judging
def flags_of(doc: dict) -> list[dict]:
    return list((doc.get("quality") or {}).get("flags") or [])


def refused(doc: dict) -> bool:
    return any(f.get("severity") == "refuse" for f in flags_of(doc))


def review_codes(doc: dict) -> set:
    return {f["code"] for f in flags_of(doc) if f.get("severity") in REVIEW}


def tooth_check(V, F, gt, pred) -> dict:
    """Numbering against ground truth with the benchmark's own definitions: every number correct (T-03 as read in
    G-31: all ground-truth teeth identified and no extra tooth) and detection (T-06). ``wrong``: ground-truth teeth
    whose vertices do not carry their code by majority (for the report)."""
    from .bench import score_row

    gt, pred = np.asarray(gt, dtype=np.int64), np.asarray(pred, dtype=np.int64)
    s = score_row(np.asarray(V), np.asarray(F), {"labels": gt}, pred)
    maj = _majority_map(gt, pred)
    extra = sorted(int(c) for c in str(s.get("extra") or "").split())     # the scorer lists the codes: "32 33 34"
    return {"ok": s.get("all_correct") == 1.0, "tia": s.get("tooth_identification"), "extra": len(extra),
            "extra_codes": extra, "missed": int(s.get("det_fn") or 0),
            "wrong": sorted(c for c, m in maj.items() if m != c)}


def _majority_map(labels_a, labels_b) -> dict:
    """Code in a -> majority code in b over the same vertices."""
    out = {}
    for c in sorted(int(x) for x in np.unique(labels_a) if 0 < x < 255):
        vals, cnt = np.unique(labels_b[labels_a == c], return_counts=True)
        out[c] = int(vals[np.argmax(cnt)])
    return out


def corresponding(case: Case, labels: np.ndarray, base_doc: dict):
    """(base labels, case labels) on corresponding vertices: the same vertex (mirror), the base vertex a vertex was
    made from (subdivision, mesh defects), or the nearest base vertex (decimation)."""
    base = np.asarray(base_doc["labels"], dtype=np.int64)
    if case.kind == "mirror":
        return base, labels
    if case.vertex_of_base is not None:
        idx = np.flatnonzero(case.vertex_of_base >= 0)
        return base[case.vertex_of_base[idx]], labels[idx]
    from scipy.spatial import cKDTree

    nn = cKDTree(np.asarray(base_doc["_V"]) if "_V" in base_doc else case.V).query(case.V)[1]
    return base[nn], labels


def _verdict(ok: bool, doc: dict, detail: str, codes: set | None = None) -> dict:
    if ok:
        return {"outcome": "pass", "detail": detail}
    flagged = bool(review_codes(doc) & codes) if codes else bool(review_codes(doc))
    return {"outcome": "fail_flagged" if flagged else "fail_silent", "detail": detail}


def judge(case: Case, doc: dict, base_doc: dict | None = None) -> dict:
    """The outcome of one case from its document (and the base scan's document where the check is relative)."""
    labels = np.asarray(doc.get("labels") or [], dtype=np.int64)
    if case.kind == "units":
        if refused(doc):
            return {"outcome": "pass" if review_codes(doc) & UNITS_REFUSAL else "fail_flagged", "detail": "refused"}
        s = (doc.get("mesh") or {}).get("scale_to_mm") or 1.0
        ok = abs(s / case.info["scale_to_mm"] - 1.0) < 0.02
        return _verdict(ok, doc, f"read as {doc['mesh'].get('units_detected')} (scale {s:g}, true {case.info['scale_to_mm']:g})",
                        {"rescaled_units", "units_declared"})
    if case.kind == "jaw_swap":
        got = review_codes(doc) & JAW_FLAGS
        return {"outcome": "pass" if got else "fail_silent",
                "detail": ("flagged " + ", ".join(sorted(got))) if got else "a swapped jaw name passed"}
    if case.kind == "impression":
        if refused(doc) and review_codes(doc) & IMPRESSION_CODES:
            return {"outcome": "pass", "detail": "refused as an impression"}
        return _verdict(False, doc, "processed as a positive arch")
    if refused(doc):                                          # every other case: a refusal drops the arch
        return {"outcome": "fail_flagged", "detail": "refused: " + ", ".join(sorted(review_codes(doc)))}
    if len(labels) != len(case.V):
        return {"outcome": "fail_silent", "detail": f"index contract broken: {len(labels)} labels for {len(case.V)} vertices"}
    if case.kind == "mirror":
        if base_doc is None or refused(base_doc):
            return {"outcome": "not_scored", "detail": "no base run"}
        base, _ = corresponding(case, labels, base_doc)
        m = _majority_map(base, labels)
        bad = sorted(c for c, k in m.items() if int(mirror_fdi([c])[0]) != k)
        return _verdict(not bad, doc, "equivariant" if not bad else f"not mirrored: {bad}", NUMBERING_FLAGS)
    if case.kind in ("subdivide", "decimate") or case.ec == "EC-23":
        if base_doc is None or refused(base_doc):
            return {"outcome": "not_scored", "detail": "no base run"}
        theirs, mine = corresponding(case, labels, base_doc)
        if case.ec == "EC-23":
            lost = int(((mine == 255) & (theirs != 255)).sum())
            logged = bool((doc.get("quality") or {}).get("repairs"))
            if lost and not logged:
                return {"outcome": "fail_silent", "detail": f"{lost} original vertices lost their label without a repair log"}
        m = _majority_map(theirs, mine)
        bad = sorted(c for c, k in m.items() if k != c)
        changed = float(np.mean(mine != theirs)) if len(mine) else 0.0
        return _verdict(not bad, doc, (f"numbering as in the base run; {changed:.1%} of compared vertices changed"
                                       if not bad else f"numbering changed for {bad}"))
    if case.gt is not None:                                   # crops and real slices: against ground truth
        t = tooth_check(case.V, case.F, case.gt, labels)
        codes = ({"numbering_uncertain"} if case.ec == "EC-01" else
                 {"partial_scan", "numbering_uncertain"} if case.ec == "EC-18" else None)
        if case.ec == "EC-18" and not t["ok"] and (doc.get("scene") or {}).get("partial"):
            return {"outcome": "fail_flagged",
                    "detail": f"partial scan detected; wrong {t['wrong']}, extra teeth {t['extra_codes']}"}
        return _verdict(t["ok"], doc, "numbering correct" if t["ok"] else
                        f"wrong {t['wrong']}, extra teeth {t['extra_codes']}, missed {t['missed']}", codes)
    return {"outcome": "not_scored", "detail": "nothing to judge against"}


# ----------------------------------------------------------------------------------------------- running and scoring
def run_cases(cases: list[Case], model, out_dir, base_scans: dict | None = None, model_meta=None, log=print,
              export=None, route: str = "", model_metas: dict | None = None) -> list[dict]:
    """Every case through ``pipeline.predict_scan``; base scans (name -> Scan) run first where a check is relative.
    ``export``: a ``numbering2.RecordWriter`` that gets a numbering record of every base run and case (stage 4)."""
    from alignerseg.io import save_ply

    from .pipeline import document_device, predict_scan

    out = Path(out_dir)
    (out / "meshes").mkdir(parents=True, exist_ok=True)
    (out / "docs").mkdir(parents=True, exist_ok=True)
    device = document_device(model)          # D-90: the documents name the device that ran (was always "cpu")

    def run(case_id, V, F, units="auto"):
        p = out / "meshes" / f"{case_id}.ply"
        save_ply(p, V, F)
        try:
            doc = predict_scan(model, p, out / "docs", scan_id=case_id, model_meta=model_meta, units=units,
                               keep_result=export is not None, model_metas=model_metas, device=device)
            return doc, ""
        except Exception as exc:  # noqa: BLE001 - recorded as a silent failure
            return None, f"{type(exc).__name__}: {exc}"[:300] + " | " + traceback.format_exc(limit=1).strip()[-200:]
        finally:
            p.unlink(missing_ok=True)

    base_docs = {}
    need = {c.base for c in cases if c.kind in ("mirror", "subdivide", "decimate") or c.ec == "EC-23"}
    for name in sorted(need & set(base_scans or {})):
        s = base_scans[name]
        base_docs[name], err = run(name, s.V, s.F)
        if base_docs[name] is not None:
            base_docs[name]["_V"] = s.V
            if export is not None:
                from .numbering2 import edge_base_record

                try:
                    export.write(edge_base_record(name, base_docs[name], route))
                except Exception as exc:  # noqa: BLE001 - a record failure never changes the suite's verdict
                    log(f"  numbering record of base {name} failed: {type(exc).__name__}: {str(exc)[:120]}")
                base_docs[name].pop("_result", None)
        log(f"base {name}: {'ok' if base_docs[name] is not None else err}")
    rows = []
    for c in cases:
        doc, err = run(c.case_id, c.V, c.F, c.units)
        if doc is None:
            v = {"outcome": "fail_silent", "detail": "pipeline error: " + err}
        else:
            v = judge(c, doc, base_docs.get(c.base))
        rows.append({"ec": c.ec, "kind": c.kind, "case": c.case_id, "base": c.base,
                     "info": json.dumps(c.info, sort_keys=True), **v,
                     "flags": "" if doc is None else " ".join(sorted(review_codes(doc)))})
        log(f"{c.ec} {c.kind} {c.case_id}: {v['outcome']} - {v['detail'][:120]}")
        if export is not None:
            from .numbering2 import edge_record

            if doc is None:
                export.write({"kind": "dentalseg.numbering-record/1", "name": c.case_id, "route": route,
                              "subset": "edge", "ec": c.ec, "case_kind": c.kind, "base": c.base, "failed": 1,
                              "outcome_pipeline": v["outcome"], "detail_pipeline": "pipeline error"})
            else:
                try:
                    export.write(edge_record(c, doc, base_docs.get(c.base), route, v))
                except Exception as exc:  # noqa: BLE001 - a record failure never changes the suite's verdict
                    log(f"  numbering record of {c.case_id} failed: {type(exc).__name__}: {str(exc)[:120]}")
                doc.pop("_result", None)
    return rows


def score(rows: list[dict], catalogue: dict | None = None) -> list[dict]:
    """Per EC row: counts against the acceptance of the catalogue."""
    cat = catalogue or load_catalogue()
    out = []
    for ec in sorted({r["ec"] for r in rows}, key=lambda x: int(x.split("-")[1])):
        rs = [r for r in rows if r["ec"] == ec and r["outcome"] in OUTCOMES]
        c = cat[ec]
        n = len(rs)
        silent = sum(r["outcome"] == "fail_silent" for r in rs)
        flagged = sum(r["outcome"] == "fail_flagged" for r in rs)
        if c["k_silent"] is None:
            status = "scored by another threshold"
        elif n < int(c["n_min"]):
            status = f"unscored ({n} of {c['n_min']} cases)"
        else:
            status = "pass" if silent <= int(c["k_silent"]) and silent + flagged <= int(c["k_any"]) else "fail"
        out.append({"ec": ec, "case": c["case"], "n": n, "pass": n - silent - flagged, "fail_flagged": flagged,
                    "fail_silent": silent, "n_min": c["n_min"], "k_silent": c["k_silent"], "k_any": c["k_any"],
                    "status": status, "not_scored": sum(1 for r in rows if r["ec"] == ec) - n})
    return out


def write_report(rows: list[dict], scores: list[dict], out_dir, title: str = "") -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "edge_suite.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["ec", "kind", "case", "base", "outcome", "detail", "flags", "info"])
        w.writeheader()
        w.writerows(rows)
    L = [f"# Edge-case suite{(' — ' + title) if title else ''}", "",
         "Outcome per case: pass / fail_flagged (sent to review) / fail_silent (no flag; crashes included). A row is "
         "scored only with at least n_min cases: at most k_silent silent failures and k_any failures in all.", "",
         "| EC | case | n | pass | flagged | silent | n_min | k_silent | k_any | status |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for s in scores:
        L.append(f"| {s['ec']} | {s['case']} | {s['n']} | {s['pass']} | {s['fail_flagged']} | {s['fail_silent']} | "
                 f"{s['n_min']} | {s['k_silent'] if s['k_silent'] is not None else '–'} | "
                 f"{s['k_any'] if s['k_any'] is not None else '–'} | {s['status']} |")
    L += ["", "Cases: `edge_suite.csv`."]
    (out / "edge_suite.md").write_text("\n".join(L) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------------------------- building a suite
REAL_SLICES = {   # EC row -> frozen slices of the official test set (docs/phase2/slices)
    "EC-01": ("teeth_11_13", "teeth_10_or_fewer"),
    "EC-02": ("third_molars",),
    "EC-07": ("frame_teeth_out_of_arch_line",),
    "EC-31": ("frame_hook_shaped_arch", "frame_midline_through_central"),
}
BASES_PER_EC = {"EC-24": 20, "EC-25": 10, "EC-18": 10, "EC-23": 20, "EC-20": 100}


def load_real(name: str, sources: dict) -> Scan:
    """A Teeth3DS+-style scan with its ground truth (the benchmark's loader), in mm."""
    from .bench import load_scan

    V, F, gt, _ = load_scan(sources[name])
    jaw = "upper" if name.endswith("_upper") else "lower"
    return Scan(name, jaw, np.asarray(V, dtype=np.float64), np.asarray(F, dtype=np.int64),
                np.asarray(gt["labels"], dtype=np.int64))


def build_cases(ecs, sources: dict, slices: dict, bases: list[str], seed: int = 0, per_ec: dict | None = None,
                log=print) -> tuple[list[Case], dict]:
    """Cases for the listed EC rows: generated from the first bases of a seeded shuffle of ``bases`` (a frozen
    list, e.g. test_591), real ones from the frozen slices. -> (cases, base scans needed for relative checks)."""
    rng = np.random.default_rng(seed)
    order = [b for b in rng.permutation(sorted(bases)).tolist() if b in sources]
    per = dict(BASES_PER_EC, **(per_ec or {}))
    cache: dict = {}

    def get(name):
        if name not in cache:
            cache[name] = load_real(name, sources)
        return cache[name]

    cases, need = [], {}
    gens = {"EC-24": lambda b, i: gen_units(b, i) + gen_mirror(b, i) + gen_jaw_swap(b, i),
            "EC-25": lambda b, i: gen_density(b, i), "EC-18": lambda b, i: gen_crop(b, i),
            "EC-23": lambda b, i: gen_fuzz(b, np.random.default_rng([seed, i]), i),
            "EC-20": lambda b, i: gen_impression(b, i)}
    for ec in ecs:
        if ec in gens:
            for i, name in enumerate(order[:per.get(ec, 10)]):
                b = get(name)
                new = gens[ec](b, i)
                cases += new
                if any(c.kind in ("mirror", "subdivide", "decimate") or c.ec == "EC-23" for c in new):
                    need[name] = b
            log(f"{ec}: {sum(1 for c in cases if c.ec == ec)} generated cases")
        elif ec in REAL_SLICES:
            names = sorted({n for k in REAL_SLICES[ec] for n in slices.get(k, []) if n in sources})
            cases += slice_cases(ec, [get(n) for n in names], "+".join(REAL_SLICES[ec]))
            log(f"{ec}: {len(names)} real scans")
        else:
            log(f"{ec}: no generator or slice yet")
    for k in [k for k in cache if k not in need]:     # keep memory for the scans the relative checks need
        del cache[k]
    return cases, need
