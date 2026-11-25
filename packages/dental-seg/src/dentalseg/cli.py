"""dentalseg command line (Phase 1). The aligner-seg commands stay available as ``alignerseg``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__


def _ref(path, k=None, n=None) -> str:
    """How a file is named in messages: its stem only when it is an anonymised scan id (CLAUDE.md rule 7)."""
    from .document import SCAN_ID_RE

    path = Path(path)
    if SCAN_ID_RE.match(path.stem):
        return path.stem
    return f"file {k} of {n} ({path.suffix.lower()})" if k else f"a {path.suffix.lower() or 'file'} file"


def _safe(exc, *paths) -> str:
    """An error message with the given paths and their names removed."""
    from .privacy import scrub

    msg = str(exc)
    for p in paths:
        if p:
            for x in (str(p), str(Path(p).resolve()), Path(p).name, Path(p).stem):
                if x:
                    msg = msg.replace(x, "<file>")
    return f"{type(exc).__name__}: {scrub(msg)}"


def _tta_choice(a) -> str:
    """``--tta-mirror`` as auto / on / off (a bare flag means on; a namespace without it means auto)."""
    v = getattr(a, "tta_mirror", None)
    return {True: "on", False: "off", None: "auto"}.get(v, v) if isinstance(v, (bool, type(None))) else str(v)


def _infer_config(a, sha256: str | None = None):
    """Inference options of the command line for the model with this sha256: mirror test-time augmentation
    (``auto`` = on only for the model files it was adopted for, D-65 / G-48) and numbering v2 (D-63)."""
    from alignerseg.infer import InferConfig

    from .pipeline import mirror_tta_for

    cfg = InferConfig(tta_mirror=mirror_tta_for(sha256, _tta_choice(a)),
                      min_tooth_fraction=float(getattr(a, "min_tooth_fraction", None) or 0.0),
                      min_tooth_merge=bool(getattr(a, "min_tooth_merge", False)),
                      refine_full=bool(getattr(a, "refine_full", False)))
    if getattr(a, "refine_lam", None) is not None:          # stage 4 boundaries: measured on the pod first
        cfg.refine_lam = float(a.refine_lam)
    if getattr(a, "band_mm", None) is not None:
        cfg.band_mm = float(a.band_mm)
    if getattr(a, "renumber", None):
        cfg.renumber = a.renumber
    if getattr(a, "numbering_model", None):
        from .numbering2 import load_model

        cfg.numbering_model = load_model(a.numbering_model)
    return cfg


def _predictor(a):
    """The predictor, its model note for the documents, and the inference options as resolved per model
    (``{"tta_mirror": bool, "tta_mirror_base": bool | None}``). With ``--checkpoint-base`` the chooser also carries
    the note of each model by the name it reports (``model_metas``; audit P2-02: a document names the model that
    labelled its scan)."""
    from alignerseg.infer import ModelChooser, Predictor

    from .document import sha256_file
    from .pipeline import model_info

    cfg = _infer_config(a, sha256_file(a.checkpoint))
    pred = Predictor(a.checkpoint, device=a.device, cfg=cfg)
    meta = model_info(pred, a.checkpoint)
    inference = {"tta_mirror": bool(cfg.tta_mirror), "tta_mirror_base": None,
                 "min_tooth_fraction": float(cfg.min_tooth_fraction), "min_tooth_merge": bool(cfg.min_tooth_merge),
                 "refine_full": bool(cfg.refine_full), "refine_lam": float(cfg.refine_lam), "band_mm": float(cfg.band_mm)}
    if getattr(a, "checkpoint_base", None):
        cfg_base = _infer_config(a, sha256_file(a.checkpoint_base))
        base = Predictor(a.checkpoint_base, device=a.device, cfg=cfg_base)
        names = (Path(a.checkpoint).stem, Path(a.checkpoint_base).stem)
        metas = {names[0]: dict(meta), names[1]: model_info(base, a.checkpoint_base)}
        pred = ModelChooser(pred, base, names)
        pred.model_metas = metas
        meta["name"] = f"{meta['name']}+{names[1]}"         # only when a report names no model
        inference["tta_mirror_base"] = bool(cfg_base.tta_mirror)
    if getattr(a, "refiner", None):          # candidate A: stage 1 + the crop refiner
        from .cand_a import TwoStagePredictor

        pred = TwoStagePredictor(pred, a.refiner, device=a.device)
        note = str((pred.meta or {}).get("licence_note") or "not recorded in the checkpoint; see docs/licenses.md")
        meta = {"name": f"{meta['name']}+{Path(a.refiner).stem}",
                "sha256": sha256_file(a.refiner),
                "licence_note": f"stage 1 {Path(a.checkpoint).stem} ({meta['sha256'][:12]}): {meta['licence_note']} | "
                                f"refiner: {note}"[:1000]}       # the refiner's combined note: every scan
    return pred, meta, inference


def predict_files(a):
    """The mesh files of a predict namespace (``input``, ``--list``) and the dentition stage of each listed in
    ``--dentition-list``; OSError or ValueError on a bad list, before any model loads."""
    from alignerseg.io import MESH_EXTS

    src = Path(a.input)
    files = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.suffix.lower() in MESH_EXTS)
    if getattr(a, "list", None):
        files = listed_files(files, a.list)
    return files, _dentition_list(a, [a.scan_id or f.stem for f in files])


def predict_setup(a):
    """The predictor of a predict namespace with its note and inference settings, and the optional second route
    (G-49): what ``dentalseg predict`` loads once per run. The clinic test (stage 6) loads its routes this way."""
    pred, meta, inference = _predictor(a)
    second = second_meta = None
    if getattr(a, "second_route", None):       # G-49: off by default; measured on the clinic test
        from alignerseg.infer import Predictor

        from .document import sha256_file
        from .pipeline import model_info

        second = Predictor(a.second_route, device=a.device, cfg=_infer_config(a, sha256_file(a.second_route)))
        second_meta = model_info(second, a.second_route)
        inference["second_route"] = Path(a.second_route).stem
    _midline_args(a)
    return pred, meta, inference, second, second_meta


def predict_one(a, f, n_files: int, setup, listed: dict, keep_result: bool = False) -> dict:
    """One scan as ``dentalseg predict`` runs it: the document is written to ``a.out`` and returned (with the
    prediction itself when ``keep_result``, for the clinic test's jaw check of the swapped name)."""
    from alignerseg.dentition import stage_of

    from .pipeline import document_device, predict_scan

    pred, meta, inference, second, second_meta = setup
    sid = a.scan_id if n_files == 1 else None
    stage = stage_of(sid or f.stem, a.dentition, listed)
    return predict_scan(pred, f, a.out, jaw=a.jaw, scan_id=sid,
                        model_meta=meta, config={"units": a.units, "device": a.device, **inference,
                                                 "dentition": stage or "not_declared"},
                        device=document_device(pred, a.device),
                        units=a.units, dentition=stage, model_metas=getattr(pred, "model_metas", None),
                        crowns=bool(getattr(a, "crowns", False)), second=second, second_meta=second_meta,
                        meshes=bool(getattr(a, "meshes", False)), keep_result=keep_result)


def cmd_predict(a):
    import re

    try:                                       # a bad list stops the run before the model loads
        files, listed = predict_files(a)
    except (OSError, ValueError) as exc:
        print(f"x {exc}")
        return 2
    if getattr(a, "second_route", None) and getattr(a, "renumber", None) == "apply":
        print("x --second-route compares the networks' own numbers: use it with --renumber flag (the default)")
        return 2
    setup = predict_setup(a)
    unlike = sum(1 for f in files if not re.match(r"^[A-Z0-9]{8}_(upper|lower)\d*$", a.scan_id or f.stem))
    if unlike:
        print(f"note: {unlike} of {len(files)} names do not look like anonymiser IDs (8 capitals/digits + jaw); "
              "outputs carry the name, so make sure it is a pseudonym (K-21)")
    bad = n_refused = 0
    for k, f in enumerate(files, 1):
        try:
            doc = predict_one(a, f, len(files), setup, listed)
        except Exception as exc:  # noqa: BLE001 - report and go on with the next scan
            bad += 1
            print(f"x {_ref(f, k, len(files))}: {_safe(exc, f)}")
            continue
        flags = doc["quality"]["flags"]
        refused = [x for x in flags if x["severity"] == "refuse"]
        print(f"{'REFUSED' if refused else 'ok':8s} {doc['scan_id']}: {len(doc['teeth'])} teeth, "
              f"{len(flags)} flags" + (f" ({', '.join(x['code'] for x in refused)})" if refused else ""))
        if refused:
            _log_refusals(a.out, doc["scan_id"], refused)
            n_refused += 1
    if n_refused:
        print(f"refused: {n_refused} of {len(files)} (logged in {Path(a.out) / 'refusals.csv'})")
    return 1 if bad else 0


def listed_files(files, list_path) -> list[Path]:
    """The mesh files a list names (one scan name per line, the extension optional), in the list's order. Every
    listed name must be found once under the input: a missing or doubled name stops the run (ValueError)."""
    from alignerseg.io import MESH_EXTS

    from .bench import read_list

    names = [n[: -len(Path(n).suffix)] if Path(n).suffix.lower() in MESH_EXTS else n for n in read_list(list_path)]
    by = {}
    for f in files:
        by.setdefault(f.stem, []).append(f)
    missing = [n for n in names if n not in by]
    twice = sorted({n for n in names if len(by.get(n, ())) > 1} | {n for n in names if names.count(n) > 1})
    if missing:
        raise ValueError(f"{len(missing)} listed scan(s) not found under the input, e.g. {missing[:3]}")
    if twice:
        raise ValueError(f"{len(twice)} listed scan(s) found or listed more than once, e.g. {twice[:3]}")
    return [by[n][0] for n in names]


def _dentition_list(a, names) -> dict:
    """G-55: the per-scan stages of ``--dentition-list`` (scans it names take its stage; the others ``--dentition``);
    prints how many scans each stage covers, and a note when no scan has a declared stage."""
    from alignerseg.dentition import NOT_DECLARED_NOTE, read_dentition_list

    listed = read_dentition_list(a.dentition_list) if getattr(a, "dentition_list", None) else {}
    if listed:
        hit = [n for n in names if n in listed]
        stages = sorted({listed[n] for n in hit})
        print(f"dentition list: {len(hit)} of {len(names)} scans listed"
              + (f" ({', '.join(f'{s} {sum(listed[n] == s for n in hit)}' for s in stages)})" if hit else "")
              + (f"; {len(listed) - len(set(hit))} listed names match no scan of this run"
                 if len(listed) > len(set(hit)) else ""))
    if not getattr(a, "dentition", None) and not any(n in listed for n in names):
        print(f"note: {NOT_DECLARED_NOTE}")
    return listed


def _log_refusals(out_dir, scan_id: str, flags) -> None:
    """G-20: every refusal is counted in a journal next to the outputs (anonymised id, code, reason)."""
    import csv

    path = Path(out_dir) / "refusals.csv"
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["scan_id", "code", "reason"])
        for f in flags:
            w.writerow([scan_id, f["code"], f["reason"]])


def cmd_validate(a):
    from .validate import validate

    bad = 0
    for f in a.files:
        errs, warns = validate(json.loads(Path(f).read_text(encoding="utf-8")))
        print(f"{_ref(f)}: {'OK' if not errs else errs[:5]}" + (f"  warnings: {warns[:5]}" if warns else ""))
        bad += bool(errs)
    return 1 if bad else 0


def cmd_export_v1(a):
    from .document import to_v1
    from .validate import validate

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for f in a.files:
        doc = json.loads(Path(f).read_text(encoding="utf-8"))
        errs, _ = validate(doc)
        if errs:
            print(f"x {_ref(f)}: not a valid 2.0 document: {errs[:3]}")
            return 1
        (out / f"{doc['scan_id']}.json").write_text(json.dumps(to_v1(doc)), encoding="utf-8")
        print(f"ok {doc['scan_id']} -> {out / (doc['scan_id'] + '.json')}")
    return 0


def cmd_import_v1(a):
    from alignerseg.io import load_mesh

    from .document import from_v1, sha256_file, write

    try:
        mesh = load_mesh(a.mesh)
        v1 = json.loads(Path(a.labels).read_text(encoding="utf-8"))
        sid = a.scan_id or Path(a.mesh).stem
        doc = from_v1(v1, mesh.vertices, mesh.faces, scan_id=sid,
                      mesh_format=Path(a.mesh).suffix.lstrip(".").lower(),
                      welded=Path(a.mesh).suffix.lower() == ".stl", input_sha256=sha256_file(a.mesh),
                      status_if_missing=a.status)
        write(doc, a.out, v1=False)
    except Exception as exc:  # noqa: BLE001 - no raw names in the message
        print(f"x {_ref(a.mesh)}: {_safe(exc, a.mesh, a.labels)}")
        return 1
    print(f"ok {sid}: {len(doc['teeth'])} teeth, status {doc['meta']['status']}")
    return 0


def cmd_check_leakage(a):
    from .leakage import build_index, find_leakage, load_split, read_index, write_index

    split = load_split(a.split)
    subsets = [s for s in a.subsets.split(",") if s]
    names = sorted({n for s in subsets for n in split.get(s, [])})
    prints = None
    if a.index and Path(a.index).exists():
        prints = read_index(a.index)
    if a.data_root or a.zips:
        # scans the index lacks (or all, without an index) are fingerprinted from the data roots, and the
        # index is written back: an index made for one split can seed the check of a larger one (D-40).
        # Scans the import excluded live only in the dataset zips (--zips), like in candidate-split.
        want = [n for n in names if prints is None or n not in prints]
        if want:
            prints = dict(prints or {})
            for root in a.data_root or ():
                prints.update({k: v for k, v in build_index(root, want).items() if k not in prints})
            still = [n for n in want if n not in prints]
            if still and a.zips:
                from .bench import scan_sources
                from .leakage import prints_for

                prints = prints_for(still, scan_sources((), a.zips), prints)
            if a.index:
                write_index(prints, a.index)
    from .leakage import content_groups, cross_subset_duplicates, patient_overlaps

    problems = find_leakage(split, prints, subsets, allow_patient_overlap=bool(a.allow_patient_overlap),
                            allow_content_duplicates=bool(a.allow_content_duplicates))
    unprinted = [n for n in names if prints is not None and n not in prints]
    if unprinted:           # a content check that skips scans is not a content check: fail closed
        problems.append(f"no fingerprint for {len(unprinted)} scans (e.g. {unprinted[:3]}): the content check "
                        "is incomplete")
    counts = {s: len(split.get(s, [])) for s in subsets}
    content = (f"content checked on {len(names) - len(unprinted)} of {len(names)} scans" if prints is not None
               else "content NOT checked (no data root / index)")
    print(f"split {counts}; {content}")
    ov = patient_overlaps(split, subsets)
    if ov:
        pairs = {}
        for ss in ov.values():
            pairs[" + ".join(ss)] = pairs.get(" + ".join(ss), 0) + 1
        print(f"patients with scans in more than one subset: {len(ov)} ({pairs})"
              + (f" - allowed: {a.allow_patient_overlap}" if a.allow_patient_overlap else ""))
    if prints:
        groups = content_groups(names, prints)
        dups = cross_subset_duplicates(split, prints, subsets)
        if groups:
            print(f"same content under different names: {len(groups)} groups ({sum(map(len, groups))} scans), "
                  f"{len(dups)} pairs across subsets"
                  + (f" - allowed: {a.allow_content_duplicates}" if a.allow_content_duplicates else ""))
        if a.allow_content_duplicates:
            for x, sx, y, sy, kind in dups[:50]:
                print(f"  allowed duplicate: {kind}: {x} ({sx}) and {y} ({sy})")
        if a.duplicates_out:
            where = {n: s for s in subsets for n in split.get(s, [])}
            import csv as _csv

            Path(a.duplicates_out).parent.mkdir(parents=True, exist_ok=True)
            with open(a.duplicates_out, "w", newline="", encoding="utf-8") as fh:
                w = _csv.writer(fh)
                w.writerow(["group", "name", "subset", "sha256"])
                for k, g in enumerate(groups, 1):
                    for n in g:
                        w.writerow([k, n, where.get(n, ""), prints[n].sha256])
    for p in problems[:50]:
        print("  LEAK:", p)
    if a.report_only:       # a split no job uses (e.g. the official lists as published): findings, not a stop
        print("leakage: NONE" if not problems else f"leakage: {len(problems)} finding(s) reported - no job uses "
                                                    "this split, nothing is stopped")
    else:
        print("leakage: NONE" if not problems else f"leakage: {len(problems)} problem(s) - the job must not start")
    return 2 if problems else 0


def _midline_args(a):
    """D-44 second pass for this run (pipeline.MIDLINE); off unless asked for."""
    from . import pipeline

    m = getattr(a, "midline_pass", None)
    pipeline.MIDLINE.update(method=m or None, min_shift_mm=float(getattr(a, "midline_min_shift", 1.0) or 1.0))
    return pipeline.MIDLINE


def _sources(a):
    from .bench import scan_sources

    return scan_sources(a.data_root or (), a.zips or ())


def cmd_duplicate_labels(a):
    from .duplicates import duplicate_labels, summarize, write
    from .leakage import load_split, read_index

    rows = duplicate_labels(read_index(a.index), load_split(a.split), _sources(a))
    write(rows, a.out)
    s = summarize(rows)
    Path(a.out).with_suffix(".json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    d = s["tooth_vertex_disagreement"]
    print(f"same content under different names: {s['groups']} groups, {s['scans']} scans; across subsets "
          f"{s['groups_across_subsets']}; test scans with a copy in another subset: "
          f"{len(s['test_scans_with_a_copy_elsewhere'])}; groups whose copies carry other tooth numbers: "
          f"{s['groups_with_other_tooth_numbers']}"
          + (f"; tooth-vertex disagreement between copies: median {d['median']:.3f}, max {d['max']:.3f} "
             f"({s['copies_compared']} copies)" if d else ""))
    return 0


def cmd_bench(a):
    from .bench import bench, read_list, reproduce, summarize_bench, write_summary
    from .leakage import assert_no_leakage, load_split

    names = read_list(a.list)
    clean = None
    sources = _sources(a)
    checked = ""
    if a.train_split:          # NFR-02: the evaluated list must not overlap the model's training data
        from .leakage import prints_for, read_index

        split = load_split(a.train_split)
        ev = {"train": split.get("train", []) + split.get("val", []), "test": names}
        prints = None
        if a.leakage_index:    # content too: the index of the training scans + fingerprints of the listed ones
            prints = prints_for(ev["train"] + names, sources, read_index(a.leakage_index))
            missing = [n for n in ev["train"] + names if n not in prints]
            if missing:
                raise SystemExit(f"leakage: no fingerprint for {len(missing)} scans (e.g. {missing[:3]}); "
                                 "the content check cannot be complete")
        assert_no_leakage(ev, prints, allow_patient_overlap=bool(a.allow_patient_overlap),
                          allow_content_duplicates=bool(a.allow_content_duplicates))
        parts = (["names"] + ([] if a.allow_patient_overlap else ["patients"])
                 + (["content"] if prints and not a.allow_content_duplicates else []))
        checked = (", ".join(parts) + " disjoint" + ("" if prints else "; content NOT checked (no --leakage-index)")
                   + ("; same-content duplicates allowed and counted" if prints and a.allow_content_duplicates else "")
                   + (f"; {len(prints)} fingerprints" if prints else ""))
        from .leakage import clean_test_scans, cross_subset_duplicates

        # G-22/G-25: IDs that share a scan's content count as one patient, so the clean subset has no copies
        clean = clean_test_scans(ev, prints)
        dup_tests = sorted({n for x, sx, y, sy, _ in cross_subset_duplicates(ev, prints, ("train", "test"))
                            for n, sn in ((x, sx), (y, sy)) if sn == "test"}) if prints else []
    pred, meta, inference = _predictor(a)
    _midline_args(a)
    writer = None
    if a.export_numbering:                    # stage 4: numbering records of every scan (numbering2)
        from .numbering2 import RecordWriter

        writer = RecordWriter(a.export_numbering)
    try:
        rows = bench(pred, names, sources, a.out, mode=a.mode, export=writer,
                     route=a.route or Path(a.checkpoint).stem, subset=a.subset or Path(a.list).stem)
    finally:
        if writer is not None:
            writer.close()
    s = summarize_bench(rows, names, list_name=Path(a.list).stem)
    s["model"] = meta
    s["mode"] = a.mode
    s["inference"] = {**inference, "renumber": a.renumber or "flag",
                      "numbering_model": Path(a.numbering_model).name if a.numbering_model else None}
    from .pipeline import MIDLINE

    s["midline_pass"] = dict(MIDLINE) if MIDLINE["method"] else None
    from .bench import environment

    s["environment"] = environment(a.device, a.mode)       # code, libraries, device: runs compared for seed noise
    if clean is not None:
        s["leakage"] = {"checked_against": Path(a.train_split).name, "checked": checked,
                        "patient_overlap_allowed": a.allow_patient_overlap,
                        "content_duplicates_allowed": a.allow_content_duplicates,
                        "test_scans_with_same_content_in_training": len(dup_tests),
                        "test_scans_whose_patient_is_in_training": len(names) - len(clean)}
        if dup_tests:
            (Path(a.out) / "same_content_in_training.txt").write_text("\n".join(dup_tests) + "\n", encoding="utf-8")
        if (a.allow_patient_overlap or a.allow_content_duplicates) and len(clean) < len(names):
            from .bench import clean_stats

            s["patient_clean"] = clean_stats(rows, clean)
            (Path(a.out) / "patient_clean.txt").write_text("\n".join(clean) + "\n", encoding="utf-8")
    repro = reproduce(s, a.published) if a.published else None
    write_summary(s, a.out, repro)
    print((Path(a.out) / "summary.md").read_text(encoding="utf-8"))
    return 0 if repro is None or repro["passed"] else 2


def cmd_summarize(a):
    import csv

    from .bench import read_list, reproduce, summarize_bench, write_summary

    names = read_list(a.list)
    with open(a.per_scan, newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["name"] in set(names)]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    from .bench import write_rows

    write_rows(rows, out / "per_scan.csv")
    s = summarize_bench(rows, names, list_name=Path(a.list).stem)
    s["derived_from"] = str(Path(a.per_scan).parent.name)
    repro = reproduce(s, a.published) if a.published else None
    write_summary(s, out, repro)
    print((out / "summary.md").read_text(encoding="utf-8"))
    return 0 if repro is None or repro["passed"] else 2


def cmd_compare(a):
    from .compare import ListMismatch, compare, write_compare_md

    margins = json.loads(Path(a.margins).read_text()) if a.margins else None
    clean = Path(a.clean_list).read_text(encoding="utf-8").split() if a.clean_list else None
    slices = None
    if a.slices:
        from .slices import read_slices

        slices = read_slices(a.slices)
    try:
        res = compare(a.baseline, a.candidate, margins=margins, clean_names=clean, slices=slices)
    except ListMismatch as exc:
        print(f"refused: {exc}")
        return 1
    write_compare_md(res, a.out, a.baseline_name or Path(a.baseline).parent.name,
                     a.candidate_name or Path(a.candidate).parent.name)
    print(Path(a.out).read_text(encoding="utf-8").split("## Per-scan")[0])
    return 2 if res["not_worse_failed"] else 0


def cmd_calibrate_margins(a):
    from .compare import calibrate_margins

    chk = json.loads(Path(a.replicate_check).read_text()) if a.replicate_check else None
    envs = None
    if a.env1 or a.env2:
        if not (a.env1 and a.env2):
            raise SystemExit("--env1 and --env2 go together (the two runs' summary.json)")
        envs = tuple(json.loads(Path(p).read_text(encoding="utf-8")) for p in (a.env1, a.env2))
    out = calibrate_margins(a.run1, a.run2, replicate_check=chk, environments=envs)
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    if chk is not None and not out["_recipe"]["valid"]:
        print("the replicate did not repeat the recipe (replicate_check.json): no margin is proposed from it")
    if not out["_environment"]["same"]:
        print(f"the two runs were scored with different code, libraries, device or mode "
              f"({sorted(out['_environment']['differences'])}): no margin is proposed from them")
    fails = out["_failures"]
    if fails["run1_only"] or fails["run2_only"] or fails["both"]:
        print(f"FAILED scans: run 1 only {len(fails['run1_only'])}, run 2 only {len(fails['run2_only'])}, both "
              f"{len(fails['both'])} - no margin proposal from this pair")
    for m, v in out.items():
        if m.startswith("_"):
            continue
        miss = v["missing_values"]
        print(f"{m}: seed-to-seed {v['seed_to_seed_mean']:+.4f}, CI {v['ci'][0]:+.4f} … {v['ci'][1]:+.4f}; "
              f"proposed margin {v['proposed_margin']}"
              + (f"; no proposal: value missing for {len(miss['run1'])} scans in run 1 only, {len(miss['run2'])} in "
                 f"run 2 only, {len(miss['both'])} in both" if any(miss.values()) else "")
              + ("; ANOTHER SEED NEEDED (difference > half the margin)" if v["another_seed_needed"] else ""))
    return 0


def cmd_combine_margins(a):
    import re

    from .compare import combine_margins

    props = {}
    for p in a.proposals:
        m = re.search(r"seed(\d+)", Path(p).stem)
        label = f"seed{m.group(1)}" if m else Path(p).stem
        if label in props:
            raise SystemExit(f"two proposals for {label}")
        props[label] = json.loads(Path(p).read_text(encoding="utf-8"))
    if len(props) < 2:
        raise SystemExit("combine-margins needs the proposals of at least two replicates")
    out = combine_margins(props)
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    used = [k for k, v in out["_replicates"].items() if v["used"]]
    print(f"T-20 from {len(used)} valid replicates ({', '.join(used) or 'none'}): margin = the largest proposal per "
          "metric; the half-margin rule is not applied again and no further seed is run (G-27)")
    for k, v in out["_replicates"].items():
        if not v["used"]:
            print(f"  {k} left out: {v['excluded_because']}")
    if not out["_enough_replicates"]:
        print("  fewer than two valid replicates: no margin")
    missing = []
    for m, v in out.items():
        if m.startswith("_"):
            continue
        parts = ", ".join(f"{k} {x}" for k, x in v["proposed"].items())
        print(f"{m}: " + (f"margin {v['margin']}" if v["valid"] else "NO MARGIN (a proposal is missing or invalid)")
              + f" ({parts})")
        if not v["valid"]:
            missing.append(m)
    return 2 if missing else 0


def cmd_training_split(a):
    from .baselines import parse_counts, training_split

    split, rep = training_split(a.checkpoint, rebuilt=a.rebuilt, orig_runs=a.orig_run,
                                expect=parse_counts(a.expect) if a.expect else None)
    Path(a.out).write_text(json.dumps(split, indent=1), encoding="utf-8")
    Path(a.out).with_suffix(".check.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(f"training split of {Path(a.checkpoint).stem}: {rep['source']}; counts {rep['counts']}"
          + (f" (recorded {rep['expected_counts']}: {'same' if rep['counts_match'] else 'DIFFERENT'})"
             if "expected_counts" in rep else "")
          + (f"; rebuilt split {'identical' if rep['rebuilt_same_as_original'] else 'DIFFERENT'}"
             if "rebuilt_same_as_original" in rep else ""))
    for p in rep["problems"]:
        print("  note:", p)
    # counts other than the recorded ones: the split may not be the baseline's own - a finding for the report
    return 2 if rep.get("counts_match") is False else 0


def cmd_same_environment(a):
    from .bench import same_environment

    same, diff = same_environment(*(json.loads(Path(p).read_text(encoding="utf-8")) for p in (a.summary_a, a.summary_b)))
    print("same environment" if same else "different environment: " + "; ".join(f"{k}: {v[0]} vs {v[1]}"
                                                                              for k, v in diff.items()))
    return 0 if same else 2


def cmd_replicate_config(a):
    import yaml

    from .replicate import replicate_config

    try:
        cfg, diff = replicate_config(a.checkpoint, a.seed, a.epochs, a.processed, a.split, a.out_dir)
    except ValueError as exc:
        print(f"replicate-config: {exc}")
        return 2
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    Path(a.out).with_suffix(".diff.json").write_text(json.dumps(diff, indent=1, default=str), encoding="utf-8")
    print(f"replicate config -> {a.out}; differences from the stored config of {Path(a.checkpoint).name}:")
    for k, (old, new) in diff.items():
        print(f"  {k}: {old!r} -> {new!r}")
    return 0


def cmd_replicate_check(a):
    from .replicate import baseline_info, check

    base = baseline_info(a.checkpoint) if a.checkpoint else None
    res = check(a.split, a.expect_train, a.expect_val, a.orig_split, a.run_dir, a.expect_epochs,
                a.epoch_tolerance, a.orig_metrics, processed_dir=a.processed, orig_index=a.orig_index,
                baseline=base, previous_attempt=a.previous_attempt, seed=a.seed)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    o = res["original_run"]
    print(f"split train/val {res['split']['train']}/{res['split']['val']}"
          + (f"; preprocessed data identical to the original: {res['inputs']['identical_to_original']}"
             if "inputs" in res else "")
          + (f"; original run {o['epochs']} epochs" if isinstance(o, dict) else f"; {o}")
          + (f"; epochs {res['epochs']}" if "epochs" in res else "")
          + ("; recipe repeated" if res["valid"] else "; NOT a pure seed replicate: " + "; ".join(res["problems"])))
    return 0 if res["valid"] else 2


def cmd_verify_handedness(a):
    from .bench import read_list
    from .handedness import read_rows, run, summarize, summary_lines

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.from_csv:          # judge an earlier measurement again under the current criterion and table
        s = summarize(read_rows(a.from_csv))
    elif a.list:
        s = run(read_list(a.list), _sources(a), out / "handedness.csv", workers=a.workers)
    else:
        raise SystemExit("verify-handedness needs --list (measure) or --from-csv (judge an earlier measurement)")
    (out / "handedness.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    for line in summary_lines(s):
        print(line)
    return 0 if s["conv02_pass"] else 2


def _target_faces(a) -> int:
    if a.target_faces:
        return int(a.target_faces)
    if a.checkpoint:      # the decimation the model was trained on (its prediction uses the same)
        import torch

        # weights_only: a model file from another machine must not be able to run code
        return int(torch.load(a.checkpoint, map_location="cpu", weights_only=True)["meta"]["target_faces"])
    return 16000


def cmd_jaw_features(a):
    from .bench import read_list
    from .jawcheck import gt_feature_rows, write_table

    rows = gt_feature_rows(read_list(a.list), _sources(a), target_faces=_target_faces(a), workers=a.workers)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    write_table(rows, a.out)
    return 0 if not any(r.get("error") for r in rows) else 2


def cmd_jaw_fit(a):
    from . import __version__
    from .document import sha256_file
    from .jawcheck import fit, package, read_table, save_model

    rows = []
    for t in a.train:
        rows += read_table(t)
    n_drop = 0
    if a.exclude:
        drop = {x.split(",")[0].strip() for x in Path(a.exclude).read_text().splitlines() if x.strip()}
        n_drop = sum(1 for r in rows if r["name"] in drop)
        rows = [r for r in rows if r["name"] not in drop]
    m = fit(rows, folds=a.folds)
    report = m["_report"]
    # the saved model carries its dataset manifest and where its tables came from (rule 8), never scan names
    source = {"tables": [{"file": Path(t).name, "sha256": sha256_file(t)} for t in a.train],
              "excluded": n_drop, "dentalseg": __version__}
    m = package(m, a.licence_note, source)
    save_model(m, a.out)
    t, th = m["training"], m["thresholds"]
    print(f"jaw model: {t['n']} scans ({t['upper']} upper, {t['lower']} lower), lambda {m['lambda']}, "
          f"cross-validated accuracy {t['cv_accuracy']:.4f}, log-loss {t['cv_logloss']:.4f}")
    print(f"thresholds on P(stated jaw): conflict < {th['t_conflict']}, unsure < {th['t_verified']} "
          f"(lowest out-of-fold support for the true jaw {th['min_s_correct']}; safety {th['safety']}); "
          f"fewest teeth in a training scan {t['n_teeth_min']}")
    c = t["cv_correct_names"]
    print(f"correctly named training scans, out of fold (thresholds only): agree {c['agree']}, unsure {c['unsure']}, "
          f"conflict {c['conflict']}")
    print("hardest: " + ", ".join(f"{h['name']} {h['s_true_jaw']}" for h in report["hardest"][:5]))
    return 0


def cmd_jaw_eval(a):
    import csv

    from .jawcheck import evaluate, load_model, read_table

    m = load_model(a.model)
    res = evaluate(m, read_table(a.features))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    per = res.pop("per_scan")
    with open(out / "jaw_eval_per_scan.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "jaw", "p_upper", "correct", "swapped", "reason"])
        w.writeheader()
        w.writerows(per)
    (out / "jaw_eval.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    c, sw = res["correct"], res["swapped"]
    print(f"{res['n']} scans (rule {res['rule']}; frame cue known for {res['front_checks_known']}). Correct names: "
          f"agree {c['agree']}, unverified {c['unsure']}, conflict {c['conflict']} (false alarms). Swapped copies: "
          f"flagged {sw['unsure'] + sw['conflict']} of {res['n']} ({res['swapped_flagged_rate']:.1%}; conflict "
          f"{sw['conflict']}, unverified {sw['unsure']}), missed {sw['agree']}")
    return 0 if not res["missed_swaps"] and not res["false_conflicts"] else 2


def cmd_frame_diagnostics(a):
    from .framediag import diagnose, read_scan_list

    rows = diagnose(read_scan_list(a.list), _sources(a), a.out, workers=a.workers, render=not a.no_render)
    return 0 if not any(r.get("error") for r in rows) else 2


def cmd_label_stats(a):
    from .labelstats import label_stats, summary_lines, write_stats

    s = label_stats(a.roots)
    for line in summary_lines(s):
        print(line)
    if a.out:
        write_stats(s, a.out)
    return 0


def cmd_official_lists(a):
    from alignerseg.teeth3ds import official_split

    assign = official_split(a.split_dir)
    if not assign:
        print("official split files not found")
        return 1
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for subset in ("train", "test"):
        names = sorted(n for n, s in assign.items() if s == subset)
        (out / f"official_{subset}.txt").write_text("\n".join(names) + "\n", encoding="utf-8")
        print(f"official {subset}: {len(names)} scans -> {out / f'official_{subset}.txt'}")
    if a.import_split:
        sp = json.loads(Path(a.import_split).read_text())
        names = sorted(sp.get("test", []))
        (out / "accepted_test.txt").write_text("\n".join(names) + "\n", encoding="utf-8")
        print(f"accepted test (import): {len(names)} scans -> {out / 'accepted_test.txt'}")
    return 0


def _lines(path) -> list[str]:
    return [x.strip() for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def cmd_candidate_split(a):
    from .candsplit import difference_explained, make_candidate_split, same_split, write
    from .leakage import read_index

    prints = read_index(a.index)
    train_names, test_names = _lines(a.train), _lines(a.test)
    if a.data_root or a.zips:      # fingerprints the index lacks (e.g. scans the import excluded) from the data
        from .leakage import prints_for

        prints = prints_for(train_names + test_names, _sources(a), prints)
    split, report = make_candidate_split(train_names, test_names, prints, val_frac=a.val_frac, seed=a.seed)
    write(split, report, a.out)
    n = report["n"]
    print(f"candidate split: train {n['train']}, val {n['val']} ({report['val_patients']} patients), test {n['test']}; "
          f"{len(report['dropped'])} copies dropped; {len(report['without_print'])} scans without a fingerprint; "
          f"leakage problems {len(report['problems'])}")
    rc = 2 if report["problems"] else 0
    if a.expect:
        frozen = json.loads(Path(a.expect).read_text(encoding="utf-8"))
        diff = same_split(frozen, split)
        if not diff:
            print("same as the frozen split")
        else:
            print("DIFFERS from the frozen split: " + "; ".join(diff))
            rep_path = Path(a.expect).with_name("split_report.json")       # the frozen split's own report
            frozen_report = json.loads(rep_path.read_text(encoding="utf-8")) if rep_path.exists() else None
            why = difference_explained(frozen, frozen_report, split, report)
            if why:
                print("not explained by the fingerprints the frozen split lacked: " + "; ".join(why))
                rc = rc or 3
            else:
                print(f"explained: the frozen split lacked the fingerprints of {len(frozen_report['without_print'])} "
                      "scans; the rebuilt split (every fingerprint) replaces it - review the difference")
                rc = rc or 4
    return rc


def cmd_slices(a):
    import csv

    from .leakage import read_index
    from .slices import build_slices, write_slices

    with open(a.report, newline="") as fh:
        report_rows = list(csv.DictReader(fh))
    conv05 = None
    if a.conv05:
        with open(a.conv05, newline="") as fh:
            conv05 = list(csv.DictReader(fh))
    prints = read_index(a.index) if a.index else None
    sl = build_slices(_lines(a.official_test), _lines(a.accepted_test), report_rows,
                      _lines(a.official_train) if a.official_train else (), prints, conv05)
    man = write_slices(sl, a.out, sources={"import_report": Path(a.report).name,
                                           "index": Path(a.index).name if a.index else "",
                                           "conv05": Path(a.conv05).name if a.conv05 else ""})
    for k, m in man["slices"].items():
        print(f"{k:32s} {m['n']:4d}  {m['description']}")
    return 0


def cmd_slice_report(a):
    from .slices import read_rows, read_slices, slice_report, write_slice_report

    rows = slice_report(read_rows(a.per_scan), read_slices(a.slices))
    write_slice_report(rows, a.out, a.name or Path(a.per_scan).parent.name)
    print(Path(a.out).read_text(encoding="utf-8"))
    return 0


def cmd_edge_suite(a):
    from . import edgesuite as es
    from .slices import read_slices

    sources = _sources(a)
    slices = read_slices(a.slices)
    ecs = [x.strip() for x in a.ec.split(",") if x.strip()]
    per = {k: a.bases_per_ec for k in es.BASES_PER_EC} if a.bases_per_ec else None
    cases, need = es.build_cases(ecs, sources, slices, slices[a.bases], seed=a.seed, per_ec=per)
    if a.kinds:                               # e.g. mirror,subdivide,decimate: only these generated kinds
        keep = {x.strip() for x in a.kinds.split(",") if x.strip()}
        cases = [c for c in cases if c.kind in keep]
        need = {k: v for k, v in need.items() if any(c.base == k for c in cases)}
    pred, meta, inference = _predictor(a)
    writer = None
    if a.export_numbering:
        from .numbering2 import RecordWriter

        writer = RecordWriter(a.export_numbering)
    try:
        rows = es.run_cases(cases, pred, a.out, base_scans=need, model_meta=meta, export=writer,
                            model_metas=getattr(pred, "model_metas", None),
                            route=a.route or Path(a.checkpoint).stem)
    finally:
        if writer is not None:
            writer.close()
    scores = es.score(rows)
    es.write_report(rows, scores, a.out, Path(a.checkpoint).stem + (" + mirror" if inference["tta_mirror"] else ""))
    print(Path(a.out, "edge_suite.md").read_text(encoding="utf-8"))
    return 0


def _routes(items, what: str) -> dict:
    """route=path arguments -> {route: [paths]}."""
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"{what}: give route=path (e.g. teeth3ds_v1=records.jsonl), not {it!r}")
        k, v = it.split("=", 1)
        out.setdefault(k.strip(), []).append(v.strip())
    return out


def _read_routes(items, what: str) -> dict:
    from .numbering2 import read_records

    return {route: [r for p in paths for r in read_records(p)] for route, paths in _routes(items, what).items()}


def cmd_numbering_gt(a):
    from .numbering2 import gt_records_from_prepared, write_records

    files = sorted(Path(a.prepared).glob("*.npz"))
    if a.list:
        keep = set(_lines(a.list))
        files = [f for f in files if f.stem in keep]
        missing = sorted(keep - {f.stem for f in files})
        if missing and not a.allow_missing:
            raise SystemExit(f"{len(missing)} listed scans have no preprocessed file (e.g. {missing[:3]})")
        if missing:
            print(f"{len(missing)} listed scans have no preprocessed file (e.g. {missing[:3]}): left out")
    recs = gt_records_from_prepared(files, a.subset)
    write_records(recs, a.out)
    empty = sum(1 for r in recs if not r.get("regions"))
    print(f"{len(recs)} ground-truth records ({empty} without two tooth regions) -> {a.out}")
    return 0


def cmd_partial_cues(a):
    """D-69: the partial-scan cues of training scans with their ground truth, whole and cropped as EC-18 does."""
    import csv
    from concurrent.futures import ProcessPoolExecutor

    from .partial import CALIBRATION_FIELDS, calibration_summary

    names = _lines(a.list)
    sources = _sources(a)
    missing = [n for n in names if n not in sources]
    if missing and not a.allow_missing:
        raise SystemExit(f"{len(missing)} listed scans not found in the data sources, e.g. {missing[:3]}")
    names = [n for n in names if n in sources]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    jobs = [(n, sources[n], not a.no_crops) for n in names]
    with ProcessPoolExecutor(max_workers=max(1, a.workers)) as ex:
        for k, part in enumerate(ex.map(_partial_rows, jobs, chunksize=4), 1):
            rows += part
            if k % 100 == 0 or k == len(jobs):
                print(f"  {k}/{len(jobs)} scans")
    with open(out / "partial_cues.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CALIBRATION_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (out / "partial_cues.md").write_text(calibration_summary(rows))
    print(f"{len(rows)} meshes from {len(names)} scans -> {out}")
    return 0


def _partial_rows(job):
    from .edgesuite import load_real
    from .partial import calibration_rows

    name, src, crops = job
    try:
        return calibration_rows(load_real(name, {name: src}), crops=crops)
    except Exception as exc:  # noqa: BLE001
        return [{"name": name, "variant": "full", "error": f"{type(exc).__name__}: {str(exc)[:120]}"}]


def cmd_numbering_fit(a):
    import math

    import numpy as np

    from .document import sha256_file
    from .numbering2 import LICENCE_NOTE, fit_from_gt_records, fit_from_jaw_table, read_records, save_model, type_confusion

    exclude = set()
    for p in a.exclude or []:
        exclude |= set(_lines(p))
    if bool(a.gt) == bool(a.jaw_table):
        raise SystemExit("give either --gt (ground-truth records) or --jaw-table (jaw-check features)")
    if a.gt:
        recs = [r for p in a.gt for r in read_records(p)]
        m = fit_from_gt_records(recs, source="ground-truth regions of preprocessed training scans", exclude=exclude)
        files, n_in = a.gt, len({r["name"] for r in recs} & exclude)
    else:
        from .jawcheck import read_table

        rows = [r for p in a.jaw_table for r in read_table(p)]
        m = fit_from_jaw_table(rows, source="jaw-check ground-truth table (types 1..7, sides averaged)",
                               exclude=exclude)
        files, n_in = a.jaw_table, len({r["name"] for r in rows} & exclude)
    # the model carries its dataset manifest (rule 8): input files by digest, never scan names
    m["source_files"] = [{"file": Path(f).name, "sha256": sha256_file(f)} for f in files]
    m["excluded_scans"] = n_in
    m["licence_note"] = a.licence_note or LICENCE_NOTE
    save_model(m, a.out)
    for jaw, j in m["jaws"].items():
        md = " ".join(f"{k}:{math.exp(j['mean'][str(k)][0]):.1f}" for k in range(1, 9))
        pm = " ".join(f"{k}:{j['p_missing_inner'][str(k)]:.3f}" for k in range(1, 9))
        print(f"{jaw}: {j['n_scans']} scans; typical md (mm, scale 1) {md}")
        print(f"  P(missing between present teeth) {pm}")
        if j.get("p_last"):
            print("  P(last tooth of a side) " + " ".join(f"{k}:{j['p_last'][str(k)]:.3f}" for k in range(9)))
    if a.check_table:
        from .jawcheck import read_table

        rows = [r for p in a.check_table for r in read_table(p)]
        for jaw, C in type_confusion(m, rows).items():
            C = np.asarray(C)
            acc = np.trace(C[:, :7]) / max(C.sum(), 1)
            print(f"{jaw}: crown shape alone gives the right type for {acc:.1%} of {C.sum()} side-averaged teeth "
                  "(rows: true type 1..7; columns: type given 1..8)")
            for k in range(7):
                print(f"  {k + 1}: " + " ".join(f"{x:4d}" for x in C[k]))
    print(f"model -> {a.out} ({m['n_scans']} scans, {n_in} excluded)")
    return 0


def cmd_numbering_tune(a):
    from .numbering2 import load_model, save_model, tune

    model = load_model(a.model)
    val = _read_routes(a.val, "--val")
    res = tune(model, val, min_scans=a.min_scans)
    model["config"] = dict(res["chosen"])
    if a.ambiguous_margin is not None:
        model["config"]["ambiguous_margin"] = float(a.ambiguous_margin)
    model["tuning"] = {"rule": res["rule"], "reference": res["reference"], "default": res["default"],
                       "validation_scans": {r: sum(1 for x in v if "confusion" in x) for r, v in val.items()},
                       "grid": res["grid"]}
    save_model(model, a.out)
    print(f"validation: {model['tuning']['validation_scans']}; network {res['reference']['network']}, "
          f"v1 {res['reference']['v1']}")
    for t in sorted(res["grid"], key=lambda t: (-t["all_correct"], -t["tia"]))[:10]:
        print("  " + ", ".join(f"{k} {v}" for k, v in t.items()))
    print(f"chosen ({res['rule']}): {res['chosen']} -> {a.out}")
    return 0


def cmd_numbering_eval(a):
    import csv

    from .numbering2 import (MODES, edge_checks, edge_summary, evaluate, evaluate_edges, load_model, replay_checks,
                             review_curve, summarize, write_per_scan, write_report)

    model = None
    if a.model and all("=" not in m for m in a.model):
        model = load_model(a.model[0])
    elif a.model:                             # each route's network tuned on its own validation scans
        model = {route: load_model(paths[-1]) for route, paths in _routes(a.model, "--model").items()}
    recs = _read_routes(a.records, "--records")
    if not recs or len(recs) > 2:
        raise SystemExit("--records: one or two routes")
    modes = [m.strip() for m in a.modes.split(",") if m.strip()] if a.modes else list(MODES)
    fragments = float(getattr(a, "fragments", 0.0) or 0.0)
    if fragments > 0 and not any(m.endswith("+frag") for m in modes):
        modes.append("network+frag")          # the pipeline's numbering, then the small-tooth rule (G-50)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = evaluate(recs, model, modes=modes, fragments=fragments)
    write_per_scan(rows, out)
    summ = summarize(rows)
    checks = replay_checks(recs)
    edge_rows, ediff = [], []
    for route, er in _read_routes(a.edge, "--edge").items():
        r_e = evaluate_edges(er, model, modes=[m for m in modes if not m.endswith("+frag")], route=route)
        edge_rows += r_e
        ediff += edge_checks(er, r_e)
    edge_sum = edge_summary(edge_rows) if edge_rows else None
    if edge_rows:
        with open(out / "edge_cases.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["route", "mode", "ec", "kind", "case", "base", "outcome", "detail"])
            w.writeheader()
            w.writerows(edge_rows)
    curve = review_curve(model, recs) if model else []
    prior = None
    if a.gt_check and model:
        from .numbering2 import prior_check, read_records

        gts = [r for p in a.gt_check for r in read_records(p)]
        first = model if model.get("kind") else next(iter(model.values()))
        prior = prior_check(gts, first)
    (out / "summary.json").write_text(json.dumps({"summary": summ, "checks": checks, "edge": edge_sum,
                                                  "edge_differs": ediff, "review_curve": curve, "prior_check": prior,
                                                  "model_config": (None if model is None else model.get("config")
                                                                   if model.get("kind") else
                                                                   {r: m.get("config") for r, m in model.items()})},
                                                 indent=1) + "\n",
                                      encoding="utf-8")
    write_report(out / "numbering_eval.md", summ, checks, edge_sum, ediff if edge_rows else None, model, prior=prior)
    print((out / "numbering_eval.md").read_text(encoding="utf-8"))
    bad = any(c["scores_differ"] or c["review_differs"] or c["v1_differs"] for c in checks.values()) or bool(ediff)
    if bad:
        print("records do not reproduce the pipeline on every scan: see summary.json (checks)")
    return 2 if bad else 0


def _clinic_predict(pa, names, docs, fresh: bool = False, log=print) -> dict:
    """Runs or resumes one route of the clinic test (stage 6): the documents of ``names`` in ``docs`` (as
    ``dentalseg predict`` writes them, ``predict_one``) and the jaw check of each prediction under the swapped name
    (``docs/jaw_swapped.csv``). ``docs/route.json`` records the route's settings; while they stay the same, a scan
    with its document and its swapped-name row is not predicted again. Returns name -> swapped-name check."""
    import csv

    from . import clinic as cl
    from .document import sha256_file
    from .pipeline import mirror_tta_for

    docs = Path(docs)
    docs.mkdir(parents=True, exist_ok=True)

    def sha(p):
        return sha256_file(p) if p else None

    settings = {"checkpoint": sha(pa.checkpoint), "checkpoint_base": sha(pa.checkpoint_base),
                "second_route": sha(getattr(pa, "second_route", None)), "dentition_list": sha(pa.dentition_list),
                "tta_mirror": mirror_tta_for(sha(pa.checkpoint), _tta_choice(pa)), "device": pa.device,
                "renumber": pa.renumber or "flag", "units": pa.units}
    state, table = docs / "route.json", docs / "jaw_swapped.csv"
    same = not fresh and state.exists() and json.loads(state.read_text(encoding="utf-8")) == settings
    swapped = {}
    if same and table.exists():
        swapped = {r["name"]: {"jaw": r["jaw"], "decision": r["decision"],
                               "flagged": int(r["flagged"]) if r["flagged"] in ("0", "1") else ""}
                   for r in cl.read_csv(table)}
    else:
        state.write_text(json.dumps(settings), encoding="utf-8")
        table.unlink(missing_ok=True)
        swapped = {}
    todo = [n for n in names if not ((docs / f"{n}.json").exists() and n in swapped)]
    log(f"route {Path(pa.checkpoint).stem}: {len(names) - len(todo)} of {len(names)} scans already predicted with "
        f"these settings; {len(todo)} to predict")
    if not todo:
        return swapped
    files, listed = predict_files(pa)
    files = [f for f in files if f.stem in set(todo)]
    setup = predict_setup(pa)
    new = not table.exists()
    with open(table, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "jaw", "decision", "flagged"])
        if new:
            w.writeheader()
        for k, f in enumerate(files, 1):
            try:
                doc = predict_one(pa, f, len(files), setup, listed, keep_result=True)
            except Exception as exc:  # noqa: BLE001 - a failed scan is a failed row of the report
                log(f"x {_ref(f, k, len(files))}: {_safe(exc, f)}")
                continue
            res = doc.pop("_result", None)
            sw = cl.swapped_jaw_check(res, doc["jaw"]) if res is not None else {"jaw": "", "decision": "",
                                                                                "flagged": ""}
            swapped[doc["scan_id"]] = sw
            w.writerow({"name": doc["scan_id"], **sw})
            fh.flush()
            fl = [x["code"] for x in doc["quality"]["flags"] if x["severity"] in cl.FLAGGING]
            log(f"[{k}/{len(files)}] {doc['scan_id']}: {len(doc['teeth'])} teeth, "
                f"{doc['provenance']['runtime_s']:.0f} s" + (f", flags: {' '.join(sorted(set(fl)))}" if fl else ""))
    return swapped


def cmd_clinic_test(a):
    """Stage 6 (``clinic.py``, docs/phase2/clinic_test_uk.md): the clinician-reviewed test scans of the collect
    output through the product, once per network; the documents scored against the reviewed labels; a report and a
    zip of the files that may leave the Mac, after the privacy scan with the deny list of the private tables."""
    import re
    import zipfile

    from . import clinic as cl
    from .bench import list_sha256, scan_sources
    from .compare import compare, write_compare_md
    from .document import SPILL_GINGIVAL_MM, SPILL_INTERPROXIMAL_MM, sha256_file
    from .pipeline import mirror_tta_for
    from .privacy import privacy_scan

    out = Path(a.out)
    routes = [(Path(a.checkpoint).stem, a.checkpoint, a.second_route)]
    for c in a.candidate or []:
        nm, path = c.split("=", 1) if "=" in c else (Path(c).stem, c)
        routes.append((nm, path, None))
    names_r = [r[0] for r in routes]
    if len(set(names_r)) != len(names_r) or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", n) for n in names_r):
        print(f"x route names must be distinct letters, digits, _ . - (got {names_r}); name a candidate NAME=CHECKPOINT")
        return 2
    for _, path, second in routes:
        for p in (path, second, a.checkpoint_base):
            if p and not Path(p).is_file():
                print(f"x model file not found: {Path(p).name}")
                return 2
    statuses = tuple(a.statuses)
    try:
        rows = cl.test_list(a.labels, a.selection, statuses)
        deny, deny_src = deny_list(a)
    except (OSError, ValueError, KeyError) as exc:
        print(f"x {_safe(exc, a.selection, a.labels)}")
        return 2
    out.mkdir(parents=True, exist_ok=True)
    names = [r["name"] for r in rows if r["included"]]
    if a.limit:
        for r in rows:
            if r["included"] and r["name"] not in names[: a.limit]:
                r.update(included=0, reason="beyond --limit (a trial run)")
        names = names[: a.limit]
    cl.write_csv(rows, out / "list.csv", cl.LIST_FIELDS)
    if not names:
        print(f"x no scan to test: none of the {len(rows)} test scans is in the collect output with status "
              f"{', '.join(statuses)} (see list.csv)")
        return 2
    (out / "scans.txt").write_text("\n".join(names) + "\n", encoding="utf-8")
    if not deny:
        print("note: no deny list (--deny-table ids.csv): the privacy scan looks for dates only")
    if statuses != cl.REVIEWED:
        print(f"note: statuses {', '.join(statuses)} included - a trial of the tooling, not the clinic test (K-08)")
    left = {}
    for r in rows:
        if not r["included"]:
            key = ("not collected" if r["reason"].startswith("not in the collect") else
                   "deferred" if r["reason"].startswith("tagged deferred") else
                   "beyond --limit" if r["reason"].startswith("beyond") else "not reviewed")
            left[key] = left.get(key, 0) + 1
    report = {"statuses": list(statuses), "x_g_mm": SPILL_GINGIVAL_MM, "x_t_mm": SPILL_INTERPROXIMAL_MM,
              "device": a.device, "code_version": f"dental-seg {__version__}", "list_sha256": list_sha256(names),
              "list": {"selected": len(rows), "collected": sum(1 for r in rows if not r["reason"].startswith("not in")),
                       "included": len(names), "patients": len({r["patient"] for r in rows if r["name"] in names}),
                       "left_out": left},
              "routes": {}, "comparisons": {}}
    sources = scan_sources([a.labels])
    for name, ckpt, second in routes:
        argv = ["predict", str(a.labels), "--out", str(out / f"docs_{name}"), "--list", str(out / "scans.txt"),
                "--checkpoint", ckpt, "--device", a.device]
        argv += ["--checkpoint-base", a.checkpoint_base] if a.checkpoint_base else []
        argv += ["--second-route", second] if second else []
        argv += ["--dentition-list", a.dentition_list] if a.dentition_list else []
        argv += ["--tta-mirror", a.tta_mirror] if a.tta_mirror else []
        pa = build_parser().parse_args(argv)
        swapped = _clinic_predict(pa, names, out / f"docs_{name}", fresh=a.fresh)
        prow, teeth = cl.score_route(out / f"docs_{name}", sources, names, name, swapped)
        cl.write_csv(prow, out / f"per_scan_{name}.csv", cl.PER_SCAN_FIELDS)
        cl.write_csv(teeth, out / f"teeth_{name}.csv", cl.TEETH_FIELDS)
        sha = sha256_file(ckpt)
        report["routes"][name] = {"model": Path(ckpt).stem, "sha256": sha,
                                  "second_route": Path(second).stem if second else "",
                                  "tta_mirror": "on" if mirror_tta_for(sha, _tta_choice(pa)) else "off",
                                  "summary": cl.summarize_route(prow, teeth)}
    base = routes[0][0]
    for name, _, _ in routes[1:]:
        res = compare(out / f"per_scan_{base}.csv", out / f"per_scan_{name}.csv")
        path = out / f"compare_{name}.md"
        write_compare_md(res, path, base, name)
        path.write_text("> Clinic test, n = 30: indicative (T-21). The T-20 margins were set on the 600 Teeth3DS+ "
                        "scans; here the verdicts below decide nothing on their own.\n\n"
                        + path.read_text(encoding="utf-8"), encoding="utf-8")
        report["comparisons"][name] = {"baseline": base, "metrics": {
            m: {k: v[k] for k in ("baseline", "candidate", "mean", "lo", "hi", "better", "worse")}
            for m, v in res["metrics"].items()}}
    share = ["clinic_test.md", "clinic_test.json", "list.csv"] + [
        f"{p}_{n}.{e}" for n in names_r for p, e in (("per_scan", "csv"), ("teeth", "csv"))] + [
        f"compare_{n}.md" for n in names_r[1:]]
    found = []
    for _ in range(2):                         # the report states the scan's result, then is scanned itself
        cl.write_report(report, out)
        found = privacy_scan([out / f for f in share], deny)
        report["privacy"] = {"errors": sum(f["severity"] == "error" for f in found),
                             "warnings": sum(f["severity"] != "error" for f in found),
                             "deny_entries": len(deny), "deny_sources": deny_src}
    lines = ["# Privacy scan (NFR-07) of the clinic test's shareable files", "",
             f"{report['privacy']['errors']} errors, {report['privacy']['warnings']} warnings; deny list: "
             f"{len(deny)} entries from {deny_src}.", "", "| severity | kind | where | excerpt (masked) |",
             "|---|---|---|---|"] + [f"| {f['severity']} | {f['kind']} | {f['where']} | "
                                    f"{f['excerpt'].replace('|', '/')} |" for f in found[:500]]
    (out / "privacy.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print((out / "clinic_test.md").read_text(encoding="utf-8"))
    zpath = out / "clinic_test_results.zip"
    zpath.unlink(missing_ok=True)
    if report["privacy"]["errors"]:
        print(f"x the privacy scan found {report['privacy']['errors']} error(s) (privacy.md): no zip was written; "
              "nothing of this run leaves the Mac until they are resolved")
        return 2
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in share + ["privacy.md"]:
            z.write(out / f, f)
    print(f"-> {zpath.name}: the report, per-scan and per-tooth rows under the anonymised names, the privacy scan. "
          f"The documents (docs_*) stay on this Mac.")
    return 0


def deny_list(a) -> tuple[list[str], str]:
    """The deny values of ``--deny`` (one per line) and ``--deny-table`` (the private tables: ids.csv,
    scans_private.csv), and a description of where they came from (never the values)."""
    from .privacy import deny_values_from_tables

    vals = list(_lines(a.deny)) if getattr(a, "deny", None) else []
    tables = getattr(a, "deny_table", None) or []
    if tables:
        vals += deny_values_from_tables(tables)[0]
    src = ", ".join(x for x in ((f"{len(tables)} private table(s)" if tables else ""),
                                ("a list" if getattr(a, "deny", None) else "")) if x) or "none"
    return sorted(set(vals)), src


def cmd_privacy_scan(a):
    from .privacy import privacy_scan

    deny, _ = deny_list(a)
    found = privacy_scan(a.paths, deny)
    errors = [f for f in found if f["severity"] == "error"]
    lines = [f"# Privacy scan (NFR-07)", "", f"{len(errors)} errors, {len(found) - len(errors)} warnings; deny list: "
             f"{'yes (' + str(len(deny)) + ' entries)' if deny else 'none'}.", "",
             "| severity | kind | where | excerpt (masked) |", "|---|---|---|---|"]
    lines += [f"| {f['severity']} | {f['kind']} | {f['where']} | {f['excerpt'].replace('|', '/')} |" for f in found[:2000]]
    text = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text if len(found) <= 50 else "\n".join(lines[:56]) + f"\n... ({len(found)} findings; full list in --out)")
    return 2 if errors else 0


def cmd_register_models(a):
    """Audit P1-04: registry entries and sha256 lines for the model files of a pod run, written before the pod stops."""
    from .podseal import find_models, registry_entries, registry_yaml, sha256sums

    run_dir, out = Path(a.run_dir), Path(a.out or a.run_dir)
    out.mkdir(parents=True, exist_ok=True)
    models = find_models(run_dir)
    entries = registry_entries(models, a.run, run_dir, a.archive or f"models_{a.run}.zip", package=a.package)
    (out / f"registry_{a.run}.yaml").write_text(registry_yaml(entries, a.run), encoding="utf-8")
    (out / "SHA256SUMS_models.txt").write_text(sha256sums(models, base=run_dir), encoding="utf-8")
    for e in entries:
        print(f"{e['sha256']}  {e['lives_at'][0]}  ({e['bytes']} bytes)")
    missing = [e["id"] for e in entries if e["licence_note"].startswith("not recorded")]
    print(f"{len(entries)} model file(s) -> {out / f'registry_{a.run}.yaml'}")
    if missing:
        print("no licence note in the metadata (NFR-05): " + ", ".join(missing))
        return 2
    return 0


def cmd_cand_a_crops(a):
    from .cand_a import CropConfig, crop_split, write_training_crops
    from .leakage import load_split

    split = load_split(a.split)
    subsets = [s.strip() for s in a.subsets.split(",") if s.strip()]
    names = [n for s in subsets for n in split.get(s, [])]
    sources = _sources(a)
    missing = [n for n in names if n not in sources]
    if missing:
        raise SystemExit(f"{len(missing)} listed scans not found in the data sources, e.g. {missing[:3]}")
    cfg = CropConfig(margin_mm=a.margin_mm, crop_faces=a.crop_faces)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    rows = []
    if a.workers > 1:
        from concurrent.futures import ProcessPoolExecutor

        chunks = [names[i::a.workers] for i in range(a.workers)]
        with ProcessPoolExecutor(a.workers) as ex:
            for part in ex.map(_crop_chunk, [(ch, sources, a.out, cfg, a.seed) for ch in chunks]):
                rows += part
        Path(a.out, "crops.json").write_text(json.dumps(rows, indent=0) + "\n", encoding="utf-8")
    else:
        rows = write_training_crops(names, sources, a.out, cfg, seed=a.seed)
    sp = crop_split({s: split.get(s, []) for s in subsets}, rows)
    Path(a.out, "crops_split.json").write_text(json.dumps(sp, indent=1) + "\n", encoding="utf-8")
    bad = [r for r in rows if r.get("error")]
    print(f"crops: {sum(1 for r in rows if r.get('crop'))} from {len(names)} scans "
          f"({', '.join(f'{k} {len(v)}' for k, v in sp.items() if v)}); {len(bad)} scans failed")
    return 2 if bad else 0


def _crop_chunk(args):
    from .cand_a import write_training_crops

    names, sources, out, cfg, seed = args
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:          # each worker writes its own crops.json; files go to out
        rows = write_training_crops(names, sources, tmp, cfg, seed=seed, log=lambda *_: None)
        import shutil

        for f in Path(tmp).glob("*.npz"):
            shutil.move(str(f), Path(out) / f.name)
    return rows


def build_parser() -> argparse.ArgumentParser:
    """The command line of every subcommand; the clinic test builds its predict namespaces with it, so that they
    carry ``dentalseg predict``'s own defaults."""
    p = argparse.ArgumentParser(prog="dentalseg", description=f"dental-seg {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def model_args(s, tta_default="off"):
        s.add_argument("--refiner", help="candidate A: crop refiner checkpoint run after the whole-arch model")
        s.add_argument("--checkpoint", required=True, help="intraoral model (e.g. models/teeth3ds_v1.pt)")
        s.add_argument("--checkpoint-base", help="model for closed models with a base (e.g. models/main_v1.pt)")
        s.add_argument("--device", default="auto")
        s.add_argument("--tta-mirror", nargs="?", const="on", default=tta_default, choices=["auto", "on", "off"],
                       help="mirror test-time augmentation: also run the network on the mirrored scan and average "
                            "(side classes swapped back); auto = on only for the model files it was adopted for "
                            f"(teeth3ds_v1, D-65 / G-48); a bare flag = on (default here: {tta_default})")
        s.add_argument("--renumber", choices=["flag", "apply", "off"],
                       help="numbering check along the arch: flag (default) / apply / off")
        s.add_argument("--min-tooth-fraction", type=float, default=0.0,
                       help="stage 4 (G-50): a predicted tooth smaller than this fraction of the scan's median "
                            "predicted tooth becomes gingiva (e.g. 0.1); 0 = off (default, not adopted yet)")
        s.add_argument("--min-tooth-merge", action="store_true",
                       help="with --min-tooth-fraction: a fragment joins the tooth it touches most (gingiva if none)")
        s.add_argument("--refine-full", action="store_true",
                       help="stage 4 boundaries: graph cut on the full-resolution vertices in a band around the "
                            "boundaries, concave edges cheap to cut (off by default, not measured on real scans yet)")
        s.add_argument("--refine-lam", type=float, help="weight of the boundary term of --refine-full (default 0.3)")
        s.add_argument("--band-mm", type=float, help="band around the boundaries for --refine-full (default 1.0)")
        s.add_argument("--numbering-model", help="numbering v2 model (numbering-fit / numbering-tune); not adopted yet")

    def data_args(s):
        s.add_argument("--data-root", action="append", help="folder(s) of mesh + labels JSON pairs")
        s.add_argument("--zips", nargs="*", help="dataset zip parts (scans missing from --data-root)")

    s = sub.add_parser("predict", help="segment scans -> dental-seg 2.0 JSON + aligner-seg v1 JSON")
    s.add_argument("input", help="mesh file or folder")
    s.add_argument("--out", required=True)
    s.add_argument("--list", help="only the scans this file names (one name per line) from the input folder, e.g. "
                                  "the clinic test's scans in the collect output (stage 6); a name not found stops "
                                  "the run")
    s.add_argument("--jaw", choices=["upper", "lower"])
    s.add_argument("--scan-id", help="anonymised ID_upper / ID_lower (single file only)")
    s.add_argument("--units", default="auto", choices=["auto", "mm", "cm", "inch", "um", "m"])
    s.add_argument("--dentition", choices=["permanent", "mixed", "primary"],
                   help="the dentition stage the technician or doctor declares for every scan of this run (G-55): "
                        "mixed or primary -> a refusal document flagged primary_permanent_ambiguous and deferred, "
                        "no numbers; not declared -> numbered as a permanent dentition (declare children's scans)")
    s.add_argument("--dentition-list", metavar="CSV",
                   help="the stage per scan: rows 'name,dentition' (anonymised file name, permanent|mixed|primary); "
                        "a scan the list names takes its stage, the others --dentition (G-55)")
    s.add_argument("--crowns", action="store_true",
                   help="also write crowns/<scan_id>_<FDI>.stl, one STL per tooth in mm in the scan's frame: what "
                        "dental-ct's fusion reads (dentalct analyze/run --scan; audit P2-11, CONV-10)")
    s.add_argument("--meshes", action="store_true",
                   help="OUT-51: also write <scan_id>_segmented.ply (per-vertex label = the v1 code the labeler reads, "
                        "code = the 2.0 code, the labeler's colours), crowns/<scan_id>_<FDI>.stl and "
                        "objects/<scan_id>_object1.stl, in mm in the scan's frame, referenced from the document "
                        "(teeth[].crown_mesh, objects[].mesh); none for a refused or deferred scan")
    s.add_argument("--second-route", metavar="CHECKPOINT",
                   help="a second network (e.g. models/cand_b.pt): when its numbering does not agree with the "
                        "pipeline's, the scan gets the review flag second_route_disagrees (G-49; off by default)")
    model_args(s, tta_default="auto")           # the product path: mirror augmentation where adopted (G-48)
    s.add_argument("--midline-pass", choices=["incisor_contact", "central_area_median"],
                   help="D-44: re-centre the frame on the dental midline and predict again (off by default)")
    s.add_argument("--midline-min-shift", type=float, default=1.0,
                   help="smallest midline offset (mm) that triggers the second pass (provisional)")
    s.set_defaults(func=cmd_predict)

    s = sub.add_parser("validate", help="validate dental-seg 2.0 documents")
    s.add_argument("files", nargs="+")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("export-v1", help="2.0 documents -> aligner-seg v1 labels JSON")
    s.add_argument("files", nargs="+")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_export_v1)

    s = sub.add_parser("import-v1", help="v1 labels JSON + its mesh -> 2.0 document")
    s.add_argument("labels")
    s.add_argument("--mesh", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--scan-id")
    s.add_argument("--status", choices=["auto", "draft", "labeled", "reviewed"],
                   help="only for a file without meta.status: who made the labels (never guessed)")
    s.set_defaults(func=cmd_import_v1)

    s = sub.add_parser("check-leakage", help="train / val / test disjoint by patient and content (NFR-02)")
    s.add_argument("--split", required=True)
    s.add_argument("--subsets", default="train,val,test")
    s.add_argument("--data-root", action="append", help="folder(s) with the scans (content check)")
    s.add_argument("--zips", nargs="*", help="dataset zip parts, for scans not in the folders (e.g. excluded by the "
                                             "import)")
    s.add_argument("--index", help="fingerprint CSV: read if it exists, else written")
    s.add_argument("--allow-patient-overlap", metavar="REASON",
                   help="benchmark on an official per-scan split only (D-34); names and content stay hard checks")
    s.add_argument("--allow-content-duplicates", metavar="REASON",
                   help="benchmark on an official split that itself holds the same scan under two names only "
                        "(Teeth3DS+, G-25); the duplicates are listed, names stay a hard check")
    s.add_argument("--duplicates-out", help="CSV of every group of same-content scans (group, name, subset, sha256)")
    s.add_argument("--report-only", action="store_true",
                   help="describe a split no job uses (findings are reported, exit 2 as usual, but not worded as a stop)")
    s.set_defaults(func=cmd_check_leakage)

    s = sub.add_parser("duplicate-labels", help="same-content scans under different names and how their labels "
                                                "compare (G-25)")
    s.add_argument("--index", required=True, help="fingerprint CSV written by check-leakage")
    s.add_argument("--split", required=True, help="split.json whose subsets label the rows")
    s.add_argument("--data-root", action="append", help="folder(s) with mesh + labels pairs")
    s.add_argument("--zips", nargs="*", help="dataset zip parts, for scans not in the folders")
    s.add_argument("--out", required=True, help="CSV, one row per scan of every group; a .json summary goes next to it")
    s.set_defaults(func=cmd_duplicate_labels)

    s = sub.add_parser("bench", help="per-scan scores on a fixed scan list (+ official aggregation)")
    s.add_argument("--list", required=True, help="text file: one scan name per line")
    s.add_argument("--out", required=True)
    s.add_argument("--mode", default="baseline", choices=["baseline", "dentalseg"])
    s.add_argument("--published", help="published numbers to reproduce, e.g. teeth3ds_v1@t3d-test-591")
    s.add_argument("--train-split", help="the model's training split.json (leakage assertion before the run)")
    s.add_argument("--allow-content-duplicates", metavar="REASON",
                   help="official split that itself holds the same scan under two names only (Teeth3DS+, G-25): "
                        "counted and kept out of the patient-clean subset instead of refused")
    s.add_argument("--allow-patient-overlap", metavar="REASON",
                   help="official per-scan benchmark split only (D-34): also reports the patient-clean subset")
    s.add_argument("--leakage-index", help="fingerprints of the training scans (check-leakage --index): adds the "
                                           "content check; listed scans missing from it are fingerprinted here")
    model_args(s)
    data_args(s)
    s.add_argument("--midline-pass", choices=["incisor_contact", "central_area_median"],
                   help="D-44: re-centre the frame on the dental midline and predict again (off by default)")
    s.add_argument("--midline-min-shift", type=float, default=1.0,
                   help="smallest midline offset (mm) that triggers the second pass (provisional)")
    s.add_argument("--export-numbering", metavar="JSONL",
                   help="stage 4: also write a numbering record of every scan (regions, confusion, matches)")
    s.add_argument("--route", help="route name in the records (default: the checkpoint's file stem)")
    s.add_argument("--subset", help="subset name in the records (default: the list's file stem)")
    s.set_defaults(func=cmd_bench)

    s = sub.add_parser("summarize", help="summary of a sub-list of an existing bench run (same predictions)")
    s.add_argument("--per-scan", required=True)
    s.add_argument("--list", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--published", help="published numbers to reproduce, e.g. teeth3ds_v1@t3d-test-591")
    s.set_defaults(func=cmd_summarize)

    s = sub.add_parser("compare", help="paired per-scan comparison of two bench runs -> compare.md")
    s.add_argument("baseline", help="per_scan.csv of the baseline")
    s.add_argument("candidate", help="per_scan.csv of the candidate")
    s.add_argument("--out", required=True)
    s.add_argument("--margins", help="JSON {metric: margin}; default: the T-20 margins approved at the Phase 1 gate (G-29)")
    s.add_argument("--clean-list", help="patient_clean.txt of the bench run: the same comparison on that subset (G-22)")
    s.add_argument("--slices", help="folder of frozen slices (slices.json, e.g. docs/phase2/slices): every metric per slice")
    s.add_argument("--baseline-name")
    s.add_argument("--candidate-name")
    s.set_defaults(func=cmd_compare)

    s = sub.add_parser("calibrate-margins", help="seed-to-seed noise of a replicate run (T-20 proposal)")
    s.add_argument("run1")
    s.add_argument("run2")
    s.add_argument("--out", required=True)
    s.add_argument("--replicate-check", help="replicate_check.json: no proposal unless the recipe was repeated")
    s.add_argument("--env1", help="summary.json of run 1's bench: no proposal unless both runs share code, "
                                  "libraries, device and mode")
    s.add_argument("--env2", help="summary.json of run 2's bench")
    s.set_defaults(func=cmd_calibrate_margins)

    s = sub.add_parser("combine-margins", help="T-20 from several seed replicates: the largest proposal per "
                                               "metric (G-27; exit 2 if a metric gets no margin)")
    s.add_argument("proposals", nargs="+", help="margins_proposal_seedNN.json of each replicate (same baseline)")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_combine_margins)

    s = sub.add_parser("same-environment", help="were two bench runs scored with the same code, libraries, "
                                                "device and mode? (exit 2 if not)")
    s.add_argument("summary_a")
    s.add_argument("summary_b")
    s.set_defaults(func=cmd_same_environment)

    s = sub.add_parser("training-split", help="a baseline's training split for the leakage assertion of its "
                                              "reproduction: the original run's, else rebuilt (CONV-09; exit 2 if "
                                              "the counts differ from --expect)")
    s.add_argument("--checkpoint", required=True)
    s.add_argument("--rebuilt", help="split.json rebuilt from the current imports (merge-splits)")
    s.add_argument("--orig-run", action="append",
                   help="a candidate folder of the original run (repeatable, tried in order; default: the folder of "
                        "the split path stored in the checkpoint); used only if its metrics.csv carries the "
                        "checkpoint's fingerprint")
    s.add_argument("--expect", help="recorded train,val,test counts of the original split, e.g. 1533,68,625")
    s.add_argument("--out", required=True, help="split.json to write (a .check.json reports the choice)")
    s.set_defaults(func=cmd_training_split)

    s = sub.add_parser("replicate-config", help="training config of a seed replicate, from the checkpoint's own config")
    s.add_argument("--checkpoint", required=True)
    s.add_argument("--seed", type=int, required=True)
    s.add_argument("--epochs", type=int, required=True, help="fixed epoch count of the baseline run (no time budget)")
    s.add_argument("--processed", required=True)
    s.add_argument("--split", required=True)
    s.add_argument("--out-dir", required=True, help="training output folder")
    s.add_argument("--out", required=True, help="YAML to write (a .diff.json lists every change)")
    s.set_defaults(func=cmd_replicate_config)

    s = sub.add_parser("replicate-check", help="is the replicate a pure seed replicate? (split; epochs and LR after training)")
    s.add_argument("--split", required=True)
    s.add_argument("--expect-train", type=int)
    s.add_argument("--expect-val", type=int)
    s.add_argument("--orig-split", help="the baseline run's split.json, if still available")
    s.add_argument("--run-dir", help="training output folder (omit before training)")
    s.add_argument("--expect-epochs", type=int)
    s.add_argument("--epoch-tolerance", type=int, default=1)
    s.add_argument("--orig-metrics", help="the baseline run's metrics.csv, if still available")
    s.add_argument("--checkpoint", help="the baseline checkpoint: its config gives the schedule the runs must follow, its "
                                        "best epoch identifies the original run's metrics.csv")
    s.add_argument("--previous-attempt", help="before training: this seed's training folder, if an attempt already started")
    s.add_argument("--seed", type=int, help="the replicate's seed (must differ from the baseline's)")
    s.add_argument("--processed", help="preprocessed training data: every train/val scan must have its file")
    s.add_argument("--orig-index", help="the baseline run's copy of preprocess/index.csv, if still available")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_replicate_check)

    s = sub.add_parser("verify-handedness", help="measure the side-to-quadrant table on labelled scans (CONV-02)")
    s.add_argument("--list", help="scans to measure (one name per line)")
    s.add_argument("--from-csv", help="handedness.csv of an earlier run: judge it again (criterion G-26), no scans read")
    s.add_argument("--out", required=True)
    s.add_argument("--workers", type=int, default=1)
    data_args(s)
    s.set_defaults(func=cmd_verify_handedness)

    s = sub.add_parser("jaw-features", help="CONV-04 v1: jaw features from the ground truth of listed scans (numbers only)")
    s.add_argument("--list", required=True, help="scans (one name per line)")
    s.add_argument("--out", required=True, help="features CSV")
    s.add_argument("--checkpoint", help="the model whose decimation to use (its meta target_faces)")
    s.add_argument("--target-faces", type=int, help="decimation target (default: the checkpoint's, else 16000)")
    s.add_argument("--workers", type=int, default=1)
    data_args(s)
    s.set_defaults(func=cmd_jaw_features)

    s = sub.add_parser("jaw-fit", help="CONV-04 v1: fit the jaw check on ground-truth features (CV by patient)")
    s.add_argument("train", nargs="+", help="features CSV(s) of training scans (jaw = the true jaw)")
    s.add_argument("--out", required=True, help="model JSON")
    s.add_argument("--folds", type=int, default=5)
    s.add_argument("--exclude", help="names to leave out (first column of each line), e.g. frame failures")
    s.add_argument("--licence-note", required=True,
                   help="dataset manifest of the training tables: source, licence, permission (written into the model)")
    s.set_defaults(func=cmd_jaw_fit)

    s = sub.add_parser("jaw-eval", help="CONV-04 v1: a fitted jaw check on correctly named scans and swapped copies")
    s.add_argument("--model", required=True)
    s.add_argument("--features", required=True, help="features CSV (bench's jaw_features.csv or jaw-features)")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_jaw_eval)

    s = sub.add_parser("frame-diagnostics", help="CONV-05: frame numbers and renders of listed scans")
    s.add_argument("--list", required=True, help="CSV with name,reasons or one name per line")
    s.add_argument("--out", required=True)
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--no-render", action="store_true")
    data_args(s)
    s.set_defaults(func=cmd_frame_diagnostics)

    s = sub.add_parser("candidate-split", help="training split of the Phase 2 candidates: copies merged before splitting (K-24)")
    s.add_argument("--train", required=True, help="training pool, one name per line (accepted official training scans)")
    s.add_argument("--test", required=True, help="official test scans, one name per line")
    s.add_argument("--index", required=True, help="fingerprint index (leakage index.csv)")
    s.add_argument("--out", required=True)
    s.add_argument("--val-frac", type=float, default=0.05)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--expect", help="frozen split.json the result must equal (exit 3 if not)")
    data_args(s)
    s.set_defaults(func=cmd_candidate_split)

    s = sub.add_parser("slices", help="frozen lists and slices of the official test set (stage 0)")
    s.add_argument("--report", required=True, help="import_report.csv (ground-truth tooth sets)")
    s.add_argument("--official-test", required=True)
    s.add_argument("--accepted-test", required=True)
    s.add_argument("--official-train", help="official training list: makes the patient-clean slice (G-22)")
    s.add_argument("--index", help="fingerprint index: unifies copies for the patient-clean slice")
    s.add_argument("--conv05", help="docs/phase2/conv05_groups.csv: the CONV-05 frame-failure slices")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_slices)

    s = sub.add_parser("slice-report", help="one benchmark run summarised on every frozen slice")
    s.add_argument("--per-scan", required=True)
    s.add_argument("--slices", required=True, help="folder with slices.json")
    s.add_argument("--out", required=True, help="markdown file")
    s.add_argument("--name")
    s.set_defaults(func=cmd_slice_report)

    s = sub.add_parser("edge-suite", help="edge-case suite: generated and real cases through the pipeline, per-EC verdicts")
    s.add_argument("--slices", required=True, help="folder of frozen slices (docs/phase2/slices)")
    s.add_argument("--bases", default="test_591", help="slice whose scans the generated cases are made from")
    s.add_argument("--ec", default="EC-24,EC-25,EC-18,EC-23,EC-20,EC-01,EC-02,EC-07,EC-31")
    s.add_argument("--bases-per-ec", type=int, help="override the number of base scans of every generator")
    s.add_argument("--kinds", help="only these case kinds, comma-separated (e.g. mirror,subdivide,decimate)")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--out", required=True)
    s.add_argument("--export-numbering", metavar="JSONL", help="stage 4: also write numbering records of every run")
    s.add_argument("--route", help="route name in the records (default: the checkpoint's file stem)")
    model_args(s)
    data_args(s)
    s.set_defaults(func=cmd_edge_suite)

    s = sub.add_parser("numbering-gt", help="stage 4: ground-truth tooth regions of preprocessed training scans")
    s.add_argument("--prepared", required=True, help="folder of preprocessed .npz files (alignerseg preprocess)")
    s.add_argument("--list", help="only these scans (one name per line); all must have a file")
    s.add_argument("--allow-missing", action="store_true", help="leave out listed scans without a file (reported)")
    s.add_argument("--subset", default="train")
    s.add_argument("--out", required=True, help="records (.jsonl)")
    s.set_defaults(func=cmd_numbering_gt)

    s = sub.add_parser("numbering-fit", help="stage 4: fit the numbering v2 model (crown shape, missing teeth)")
    s.add_argument("--gt", nargs="*", help="ground-truth records (numbering-gt)")
    s.add_argument("--jaw-table", nargs="*", help="or: the jaw check's ground-truth table (first model, coarser)")
    s.add_argument("--exclude", nargs="*", help="scan lists to leave out (e.g. the validation lists used to tune)")
    s.add_argument("--check-table", nargs="*", help="jaw-check tables to report how well shape alone tells the type")
    s.add_argument("--licence-note")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_numbering_fit)

    s = sub.add_parser("numbering-tune", help="stage 4: tune numbering v2's weights on validation records")
    s.add_argument("--model", required=True)
    s.add_argument("--val", nargs="+", required=True,
                   help="route=records.jsonl of scans the route's network did not train on (repeatable)")
    s.add_argument("--min-scans", type=int, default=2, help="leave the default unless better by this many scans")
    s.add_argument("--ambiguous-margin", type=float, help="v2's review margin (the user's choice; default v1's 2.0)")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_numbering_tune)

    s = sub.add_parser("partial-cues", help="D-69: partial-scan cues of training scans, whole and cropped as "
                                            "EC-18 does, with their ground truth (calibration data)")
    s.add_argument("--list", required=True, help="scan names (training scans)")
    s.add_argument("--data-root", action="append", help="folder(s) with mesh + labels pairs")
    s.add_argument("--zips", nargs="*", help="dataset zip parts, for scans not in the folders")
    s.add_argument("--allow-missing", action="store_true")
    s.add_argument("--no-crops", action="store_true", help="whole scans only")
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_partial_cues)

    s = sub.add_parser("numbering-eval", help="stage 4: numbering modes and two routes, offline from records")
    s.add_argument("--records", nargs="+", required=True, help="route=records.jsonl (one or two routes)")
    s.add_argument("--model", nargs="*", help="numbering v2 model, or route=model per route (without: network and v1)")
    s.add_argument("--edge", nargs="*", help="route=edge records.jsonl (edge-suite --export-numbering)")
    s.add_argument("--modes", help="comma-separated, default network,v1,v2,v2_flag")
    s.add_argument("--gt-check", nargs="*", help="ground-truth records of held-out scans: the model alone, no network")
    s.add_argument("--fragments", type=float, default=0.0,
                   help="stage 4 (G-50): also the small-tooth rule with this fraction of the scan's median tooth "
                        "(adds mode network+frag unless --modes names a +frag mode)")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_numbering_eval)

    s = sub.add_parser("clinic-test", help="stage 6, on the clinic Mac: the clinician-reviewed test scans through "
                                           "the product per network, scored against the reviewed labels (T-01…T-04, "
                                           "T-13, T-14, OUT-49); a zip that may leave the Mac")
    s.add_argument("--labels", required=True, help="the collect output (data/raw/clinic_labeled: <ID>/<name>.ply + .json)")
    s.add_argument("--selection", required=True, help="selection.csv of alignerseg select: its scans of subset 'test'")
    s.add_argument("--out", required=True)
    s.add_argument("--checkpoint", required=True, help="the pipeline's network (models/teeth3ds_v1.pt)")
    s.add_argument("--second-route", metavar="CHECKPOINT",
                   help="with the pipeline's network, as dentalseg predict --second-route (G-49): its flag is measured")
    s.add_argument("--candidate", action="append", metavar="NAME=CHECKPOINT",
                   help="another network run as the pipeline's (e.g. cand_b=models/cand_b.pt), compared paired with it")
    s.add_argument("--checkpoint-base", help="model for closed models with a base (models/main_v1.pt), as in predict")
    s.add_argument("--dentition-list", metavar="CSV", help="as in predict (G-55): declared mixed or primary scans refused")
    s.add_argument("--tta-mirror", choices=["auto", "on", "off"], help="as in predict (default there: auto)")
    s.add_argument("--device", default="cpu", help="cpu on the clinic Mac (default)")
    s.add_argument("--statuses", nargs="+", default=["reviewed"], choices=["reviewed", "labeled"],
                   help="label statuses taken (default reviewed: the clinic test; with labeled: a trial of the tooling)")
    s.add_argument("--limit", type=int, help="only the first N included scans (a trial run)")
    s.add_argument("--fresh", action="store_true", help="predict every scan again (default: resume a stopped run)")
    s.add_argument("--deny", help="private identifiers, one per line (never leaves the Mac)")
    s.add_argument("--deny-table", action="append", metavar="CSV",
                   help="ids.csv, scans_private.csv: their identifying columns form the privacy scan's deny list")
    s.set_defaults(func=cmd_clinic_test)

    s = sub.add_parser("privacy-scan", help="NFR-07: dates and private identifiers in logs, reports, previews, archives, models")
    s.add_argument("paths", nargs="+", help="files or folders; zip archives are opened")
    s.add_argument("--deny", help="private identifiers, one per line (on the clinic Mac only; never leaves it)")
    s.add_argument("--deny-table", action="append", metavar="CSV",
                   help="a private table of the clinic Mac (ids.csv, scans_private.csv): the values of its identifying "
                        "columns (case, source file and its name, patient fields, sha256) join the deny list")
    s.add_argument("--out", help="markdown report (masked excerpts only)")
    s.set_defaults(func=cmd_privacy_scan)

    s = sub.add_parser("register-models", help="audit P1-04: registry entries and sha256 of a pod run's model files, "
                                               "written before the pod stops")
    s.add_argument("run_dir", help="the run folder on the pod; every .pt / .pth under it is a model of the run")
    s.add_argument("--run", required=True, help="run name, e.g. phase2_run6 (entry ids: <package>/<run>_<path>)")
    s.add_argument("--archive", help="name of the models archive the files go into (default models_<run>.zip)")
    s.add_argument("--package", default="dental-seg")
    s.add_argument("--out", help="folder for registry_<run>.yaml and SHA256SUMS_models.txt (default: the run folder)")
    s.set_defaults(func=cmd_register_models)

    s = sub.add_parser("cand-a-crops", help="candidate A: training crops around ground-truth teeth (simulated stage-1 prior)")
    s.add_argument("--split", required=True, help="scan split (e.g. docs/phase2/splits/split.json)")
    s.add_argument("--subsets", default="train,val")
    s.add_argument("--out", required=True)
    s.add_argument("--margin-mm", type=float, default=2.5)
    s.add_argument("--crop-faces", type=int, default=8000)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--workers", type=int, default=1)
    data_args(s)
    s.set_defaults(func=cmd_cand_a_crops)

    s = sub.add_parser("label-stats", help="codes, statuses and tags of labelled data (PED-07); counts only")
    s.add_argument("roots", nargs="+")
    s.add_argument("--out", help="per-code CSV")
    s.set_defaults(func=cmd_label_stats)

    s = sub.add_parser("official-lists", help="scan lists from the official Teeth3DS+ split files")
    s.add_argument("--split-dir", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--import-split", help="split.json of import-teeth3ds (accepted test scans)")
    s.set_defaults(func=cmd_official_lists)

    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
