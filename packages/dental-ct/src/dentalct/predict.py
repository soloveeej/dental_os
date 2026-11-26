"""CBCT segmentation inference: a CBCT/CT volume -> FDI-coded label map on the analysis grid.

The volume is reoriented to LPS, its grey scale is mapped onto the model's reference (the training
data's HU landmarks), it is resampled to the model spacing, cropped to the head, normalised the way
nnU-Net normalised the training data and run through nnU-Net's sliding window.  Logits are reduced
to a label map straight away; when (classes x voxels) in float16 would exceed the budget
(DENTALCT_MAX_LOGITS_GB, by default 40 % of the free memory - the 77-class model on a large CBCT),
the volume is predicted in overlapping slabs, so a full CBCT runs on the clinic's computer without a GPU
(a clinic volume stays in the clinic: R-ANON-02, OQ10 a, Q5 a; phantoms and open data run anywhere).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from . import labels as L
from . import volmeta
from .io import array_to_image, image_info, read_image, write_image, write_json
from .preprocess import default_reference, prepare_volume, resample


@dataclass
class SegResult:
    image: sitk.Image          # LPS, standardised grey scale, model spacing - the analysis grid
    labels: sitk.Image         # FDI-coded uint8 on the same grid
    info: dict = field(default_factory=dict)


def _normalise(arr: np.ndarray, model) -> np.ndarray:
    a = arr.astype(np.float32, copy=True)
    scheme = model.norm_scheme
    p = model.norm_props
    if scheme == "CTNormalization":
        np.clip(a, p["percentile_00_5"], p["percentile_99_5"], out=a)
        a -= p["mean"]
        a /= max(p["std"], 1e-8)
    elif scheme in ("ZScoreNormalization", "ZScore"):
        a -= a.mean()
        a /= max(a.std(), 1e-8)
    elif scheme in ("NoNormalization",):
        pass
    elif scheme in ("RescaleTo01Normalization",):
        a -= a.min()
        a /= max(a.max(), 1e-8)
    else:
        raise ValueError(f"normalisation {scheme} is not supported")
    return a


def head_bbox(arr: np.ndarray, spacing_zyx, P=None):
    """Bounding box of non-air voxels (soft tissue and denser) with a margin (``prediction_crop``)."""
    from .params import load_params

    P = P or load_params()
    crop = P["prediction_crop"]
    threshold, margin_mm = float(crop["threshold_hu"]), float(crop["margin_mm"])
    m = arr > threshold
    if not m.any():
        return tuple(slice(0, s) for s in arr.shape)
    idx = [np.where(m.any(axis=tuple(j for j in range(3) if j != i)))[0] for i in range(3)]
    out = []
    for i, ix in enumerate(idx):
        pad = int(np.ceil(margin_mm / spacing_zyx[i]))
        out.append(slice(max(0, ix[0] - pad), min(arr.shape[i], ix[-1] + pad + 1)))
    return tuple(out)


def _free_memory_gb() -> float | None:
    try:
        with open("/proc/meminfo") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / 1e6  # numeric: kB -> GB
    except OSError:
        pass
    return None


def logits_budget_voxels(n_classes: int, gb: float | None = None, P=None) -> int:
    """Voxels whose float16 logits fit in the budget: DENTALCT_MAX_LOGITS_GB, else ``prediction_memory``'s share of
    the free memory (its fixed budget when the free memory is unknown)."""
    if gb is None:
        from .params import load_params

        P = P or load_params()
        mem = P["prediction_memory"]
        env = os.environ.get("DENTALCT_MAX_LOGITS_GB")
        free = _free_memory_gb()
        gb = float(env) if env else (float(mem["free_memory_fraction"]) * free if free
                                     else float(mem["unknown_memory_gb"]))
    return max(1, int(gb * 1e9 / (2 * max(int(n_classes), 1))))  # numeric: bytes of a float16 logit per GB


def predict_index(predict_logits, data: np.ndarray, patch0: int, max_voxels: int,
                  log=print, P=None) -> np.ndarray:
    """Class index per voxel of ``data`` (1, Z, Y, X).  ``predict_logits(part) -> (C, z, y, x)``.
    Too large for the budget: overlapping slabs along the first axis (``prediction_slabs``: a patch over
    ``context_patch_divisor`` of context on each side, kept parts never overlap, at least a patch over
    ``min_core_patch_divisor`` per slab), each reduced to indices before the next one."""
    import torch

    from .params import load_params

    P = P or load_params()
    slabs = P["prediction_slabs"]

    def run(part):
        with torch.no_grad():
            logits = predict_logits(part)
        idx = torch.argmax(logits, dim=0).to(torch.uint8).numpy()
        del logits
        return idx

    Z = data.shape[1]
    plane = int(np.prod(data.shape[2:]))  # numeric: the axes after the first two (definition)
    if Z * plane <= max_voxels:
        return run(data)
    margin = max(1, patch0 // int(slabs["context_patch_divisor"]))
    # beyond the budget only if it must
    context = 2 * margin  # numeric: the context on both sides of a slab
    core = max(max_voxels // plane - context, max(1, patch0 // int(slabs["min_core_patch_divisor"])))
    starts = list(range(0, Z, core))
    log(f"[predict] {len(starts)} slabs of {core} slices (+{margin} context) to stay within memory")
    out = np.zeros(data.shape[1:], dtype=np.uint8)
    for s0 in starts:
        e0 = min(Z, s0 + core)
        a, b = max(0, s0 - margin), min(Z, e0 + margin)
        idx = run(np.ascontiguousarray(data[:, a:b]))
        out[s0:e0] = idx[s0 - a:e0 - a]
    return out


def segment(img: sitk.Image, model, roi: bool = True, log=print, P=None) -> SegResult:
    import torch

    from .params import load_params

    P = P or load_params()

    t0 = time.time()
    info: dict = {"model": Path(str(model.source)).name, "model_kind": model.kind, "folds": model.folds,
                  "model_sha256": getattr(model, "weights_sha256", None),
                  "device": getattr(model, "device", None), "input": image_info(img), "warnings": []}
    air = (model.intensity_reference or {}).get("air") or default_reference(P)["air"]   # the registry's, no copy
    prep = prepare_volume(img, reference=model.intensity_reference, standardize=True, P=P)
    info["preprocess"] = prep.info
    info["warnings"] += prep.info.get("warnings", [])
    image = prep.image
    sp_xyz = tuple(model.spacing_zyx[::-1])
    if not np.allclose(image.GetSpacing(), sp_xyz, rtol=float(P["training_grid"]["inference_rtol"])):
        image = resample(image, sp_xyz, default_value=air)
    arr = sitk.GetArrayFromImage(image)
    box = head_bbox(arr, model.spacing_zyx, P) if roi else tuple(slice(0, s) for s in arr.shape)
    sub = _normalise(arr[box], model)
    tf = model.transpose_forward
    data = np.ascontiguousarray(sub.transpose(tf))[None]
    info["grid"] = {"spacing_xyz": list(sp_xyz), "size_xyz": list(image.GetSize()),
                    "roi_zyx": [[s.start, s.stop] for s in box]}
    log(f"[predict] volume {list(arr.shape)} -> region {list(sub.shape)}, "
        f"spacing {sp_xyz[0]:.2f} mm, model {model.kind} ({len(model.folds)} fold(s))")
    t1 = time.time()
    n_classes = int(np.count_nonzero(model.index_to_value)) + 1
    try:
        patch0 = int(model.predictor.configuration_manager.patch_size[0])
    except AttributeError:
        patch0 = int(P["prediction_slabs"]["patch_fallback_voxels"])
    idx = predict_index(lambda part: model.predictor.predict_logits_from_preprocessed_data(
        torch.from_numpy(part)), data, patch0, logits_budget_voxels(n_classes, P=P), log=log, P=P)
    inv = np.argsort(tf)
    idx = idx.transpose(inv)
    full = np.zeros(arr.shape, dtype=np.uint8)
    full[box] = model.index_to_value[idx]
    labels = array_to_image(full, image)
    info["seconds"] = {"preprocess": round(t1 - t0, 1), "network": round(time.time() - t1, 1)}
    present = [int(v) for v in np.unique(full) if v]
    info["present"] = present
    log(f"[predict] network {time.time() - t1:.0f} s; classes found: {len(present)}")
    return SegResult(image, labels, info)


def class_volumes(lbl: np.ndarray, spacing_xyz) -> dict[int, float]:
    vox = float(np.prod(spacing_xyz))
    vals, counts = np.unique(lbl, return_counts=True)
    return {int(v): round(float(c) * vox, 1) for v, c in zip(vals, counts) if v}


def run_segmentation(input_path, model, out_dir, case_id: str | None = None, roi: bool = True,
                     postprocess: bool = True, log=print, study=None, config=None) -> dict:
    """Segment one volume and write ``<ID>_image.nii.gz``, ``<ID>_labels.nii.gz`` and
    ``<ID>_segmentation.json`` to ``out_dir`` (``<ID>`` = the study's file stem, ``case_id``).

    The dentition check (rule 3.6, R-QA-08) runs on the label map, with the age from the anonymiser's sidecar
    next to the input and the parameters of ``config`` (the configuration in force; its sha256 goes into the
    record, and ``analyze`` refuses a record made under another one): under the block the mask is the
    ``unnumbered`` variant (teeth 90 / 91, pulp merged), and neither ``segmentation.json`` nor the colour table
    names a tooth.  The orientation check (R-QA-04) uses the grey volume, the device from the sidecar, the
    doctor's confirmation (or a phantom's record) next to the input: unconfirmed, the mask is
    ``unnumbered_unsided`` (no side either).  The post-processing lines name teeth: they are printed only when
    neither check blocks.  In an adult whose quadrant shows a sign, that quadrant's teeth are left out of the
    ``teeth`` list (their numbers are not assessed)."""
    from . import doctor_age as DA
    from . import provenance as PV
    from .age_units import effective_sidecar
    from .ids import as_study_id
    from .params import load_params
    from .postprocess import postprocess_labels
    from .qa import dentition as DQ
    from .qa import orientation as OQ

    P = load_params(config)
    input_path = Path(input_path)
    sid = as_study_id(study if study is not None else (case_id or input_path.name.split(".")[0]))
    case_id = case_id or sid.file_stem
    out = Path(out_dir)
    img = read_image(input_path)
    input_sha = PV.image_digest(img)
    # the anonymiser's de-identified sidecar travels with the outputs (a converter's JSON beside a phantom or an
    # open-dataset volume is none)
    meta = volmeta.read_sidecar(input_path, foreign_ok=sid.kind in ("phantom", "public"))
    if meta is not None and meta.get("study_id") != sid.study_id:
        # its age would be dropped: a study ID that is not the volume's own stops here (S-3)
        raise ValueError("the anonymiser's sidecar next to the input belongs to another study than "
                         f"{sid.study_id}: run the volume under its own study ID")
    res = segment(img, model, roi=roi, log=log, P=P)
    lbl = res.labels
    held: list[str] = []                          # lines that name teeth or sides: shown once nothing blocks

    def hold(*a):
        held.append(" ".join(str(x) for x in a))

    if postprocess:
        lbl, rep = postprocess_labels(lbl, res.image, log=hold, P=P)
        res.info["postprocess"] = rep
    age_doc = DA.read_record(input_path)
    doctor = age_doc["age"] if age_doc is not None and DA.holds_for(age_doc, input_sha, sid.study_id) else None
    # an age read by a device profile's rule holds only while its record passes in this run (11.11.2026, review S5),
    # and PatientAge without a birth date only while the device's profile takes it as an age (12.11.2026)
    meta_now, rule_ended = effective_sidecar(meta, P, config)
    if rule_ended:
        log(f"[predict] the age of this study {rule_ended}: it reads as no age - rule 3.6 blocks the numbering as for "
            "a minor, unless the doctor gives the age (confirm-age)")
    age, age_source, age_status = volmeta.patient_age(meta_now, doctor, clinic=sid.kind == "clinic")
    if age_status == volmeta.NO_SIDECAR:
        log("[predict] no anonymiser's sidecar next to this clinic volume: nothing shows whether its header had an "
            "age - rule 3.6 blocks the numbering as for a minor (put its sidecar back next to it, or anonymise it "
            "again)")
    dent = DQ.assess(lbl, age, P, age_source=age_source, age_status=age_status)
    conf = OQ.read_confirmation(input_path)
    phantom = OQ.read_phantom_record(input_path)
    ori = OQ.assess(lbl, study_kind=sid.kind, device=(meta or {}).get("device"), confirmation_doc=conf,
                    volume_sha256=input_sha, study_id=sid.study_id, config=config, image=res.image,
                    phantom_doc=phantom)
    unsided = OQ.unconfirmed(ori)
    blocked = DQ.blocked(dent) or unsided
    if blocked:
        why = ([f"the dentition is {dent.get('type')}"] if DQ.blocked(dent) else []) + \
            (["the orientation is not confirmed"] if unsided else [])
        log(f"[predict] {' and '.join(why)} - the mask is written without tooth numbers" + (" and sides" if unsided
                                                                                           else ""))
        if held:
            log(f"[predict] {len(held)} line(s) of the post-processing not shown: they name teeth")
        if ori.get("confirmation_does_not_cover"):
            axes = sorted(p.split(":", 1)[1] for p in ori["confirmation_does_not_cover"]
                          if p.startswith("anatomy_contradicts_header:"))
            if axes:
                log("[predict] the labels contradict the header on " + ", ".join(axes) + ": the doctor looks again "
                    "and, if the header is right, confirms with --acknowledge " + " ".join(axes))
        lbl = _unnumbered_image(lbl, unsided)
        res.info = _without_numbers(res.info)
        if unsided:
            dent = DQ.without_sides(dent)
    else:
        for line in held:
            log(line)
    arr = sitk.GetArrayFromImage(lbl)
    res.info["volumes_mm3"] = {L.label_name(k): v for k, v in
                               class_volumes(arr, lbl.GetSpacing()).items()}
    if blocked:
        res.info["present"] = [int(v) for v in np.unique(arr) if v]
    else:
        withheld = set(dent.get("segments") or {})
        res.info["teeth"] = [int(v) for v in np.unique(arr) if L.is_tooth(v) and DQ.segment_of(int(v)) not in withheld]
        res.info["pulp"] = [int(v) - L.PULP_OFFSET for v in np.unique(arr) if L.is_pulp(v)
                            and DQ.segment_of(int(v) - L.PULP_OFFSET) not in withheld]
        if withheld:
            res.info["numbering_not_assessed"] = sorted(withheld)       # quadrants in words (qa.dentition)
    res.info["qa"] = {"dentition": dent, "orientation": ori, "checks_not_run": list(PV.QA_NOT_RUN)}
    res.info["mask_variant"] = "unnumbered_unsided" if unsided else "unnumbered" if blocked else "fdi"
    write_image(res.image, out / f"{case_id}_image.nii.gz")
    write_image(lbl, out / f"{case_id}_labels.nii.gz")
    colours = [int(v) for v in model.index_to_value if v]
    if blocked:
        colours = [v for v in colours if not L.numbered_values([v]) and not (unsided and L.sided_values([v]))]
        if unsided:
            colours.append(L.CANAL_UNSIDED)
    (out / "dentalct_colors.ctbl").write_text(L.slicer_color_table(values=colours), encoding="utf-8")
    res.info["provenance"] = {
        "software": {"name": "dental-ct", "version": PV.software_version()},
        "model": {"sha256": res.info.get("model_sha256"), "kind": res.info.get("model_kind"),
                  "file": res.info.get("model"), "folds": res.info.get("folds"), "device": res.info.get("device")},
        "inputs": {"input_sha256": input_sha, "image_sha256": PV.image_digest(res.image),
                   "labels_sha256": PV.image_digest(lbl)},
        "configs": config_digests(P, config)}
    doc = {"schema_version": PV.SCHEMA["segmentation"], "study_id": sid.study_id,
           "patient_pseudo_id": sid.patient_pseudo_id, "case_id": sid.case_id, "validation": dict(PV.VALIDATION),
           **res.info}
    write_json(out / f"{case_id}_segmentation.json", doc)
    if meta is not None:
        write_json(volmeta.sidecar_path(out / f"{case_id}_image.nii.gz"), meta)
    image_sha = PV.image_digest(res.image)
    if conf is not None and OQ.holds_for(conf, input_sha, sid.study_id):
        # the resampled volume keeps the orientation of the confirmed one: the confirmation holds for it too
        write_json(OQ.confirmation_path(out / f"{case_id}_image.nii.gz"), OQ.with_derived(conf, image_sha, "predict"))
    if phantom is not None and OQ.phantom_holds(phantom, input_sha, sid.study_id):
        write_json(OQ.phantom_record_path(out / f"{case_id}_image.nii.gz"),
                   OQ.with_derived(phantom, image_sha, "predict"))
    if age_source == "doctor":
        # the doctor's age decided: it holds for the resampled volume too (the same study, the same voxels resampled);
        # a record the header's age overrode is not carried (review S2)
        write_json(DA.record_path(out / f"{case_id}_image.nii.gz"), DA.with_derived(age_doc, image_sha, "predict"))
    # a later age of the doctor finds this folder (the user's decision of 09.11.2026) - for the clinic's studies and
    # phantoms, not next to an open dataset's images (recheck m12)
    if sid.kind in ("clinic", "phantom"):
        DA.note_output_folder(input_path, out, sid.study_id, config=config, log=log)
    if sid.kind == "clinic":
        # and this folder finds the volume: analyze and meshes here hold its copies against it (11.11.2026)
        DA.note_source(out / f"{case_id}_image.nii.gz", input_path, input_sha, sid.study_id)
    return {"image": str(out / f"{case_id}_image.nii.gz"),
            "labels": str(out / f"{case_id}_labels.nii.gz"), "info": res.info, "blocked": blocked,
            "unsided": unsided}


def withdraw_numbers(labels_path, dentition: dict | None, orientation: dict, log=print, who: str = "analyze",
                     keep_map: bool = False) -> bool:
    """A block decided after predict - by the analysis: the scan's numbering showed a sign, an age arrived that
    predict did not have, a confirmation no longer holds; or by the doctor's new age (``who`` ``confirm-age`` or
    ``confirm-orientation``) - takes the numbers out of predict's own files next to the label map too (rule 3.6 /
    R-QA-04: no number anywhere; S-1): the mask becomes the ``unnumbered`` (or ``unnumbered_unsided``) variant,
    ``segmentation.json`` and the colour table lose every tooth and carry the analysis' records (the colour table
    stays where another study's numbered map shares the folder), and predict's meshes of the study are removed (exact
    names; a linked meshes folder is not followed).  The meshes, the colour table and the map go first and
    segmentation.json - the record that says the numbers are withdrawn - last, so that a failure on the way leaves
    predict's verdict as it was and the same step again redoes all of it (recheck N2); each file is replaced, never
    written through a link to a file elsewhere (N3).  ``keep_map``: a label map edited after predict is the doctor's
    work and keeps its numbers - only predict's own files lose theirs, and the record keeps predict's digest, so the
    edited map is never taken for predict's (the user's decision of 11.11.2026).  With ``keep_map``, or where no map
    lies under predict's name (review m5), the record's classes and volumes are predict's own as the unnumbered
    variant gives them - read from the record, not from a map that is not predict's (m8); ``dentition`` None keeps
    the record's check (no map to judge).  Returns whether anything was rewritten."""
    from . import provenance as PV
    from .ids import strip_volume_name
    from .io import json_text, read_json, replace_image, replace_text, strip_volume_ext
    from .qa import dentition as DQ
    from .qa import orientation as OQ

    labels_path = Path(labels_path)
    stem = strip_volume_name(strip_volume_ext(labels_path.name))
    seg_path = labels_path.with_name(f"{stem}_segmentation.json")
    if not seg_path.is_file():
        return False
    unsided = OQ.unconfirmed(orientation)
    old = read_json(seg_path)
    own = not keep_map and labels_path.is_file()       # predict's own map, rewritten without numbers
    info = _without_numbers(old)
    info.pop("numbering_not_assessed", None)
    if own:
        new = _unnumbered_image(sitk.ReadImage(str(labels_path)), unsided)
        arr = sitk.GetArrayFromImage(new)
        info["present"] = [int(v) for v in np.unique(arr) if v]
        info["volumes_mm3"] = {L.label_name(k): v for k, v in class_volumes(arr, new.GetSpacing()).items()}
    else:
        info["present"], info["volumes_mm3"] = _unnumbered_record(old, unsided)
        if not labels_path.is_file():
            info["labels_not_found_at_withdrawal"] = True     # nothing to rewrite there: predict's own files only
    if dentition is not None:
        # the rest of the record's qa stays - the checks not run included (review of stage 4 of the audit, M1)
        info["qa"] = {**(info.get("qa") or {}),
                      "dentition": DQ.without_sides(dentition) if unsided else dentition, "orientation": orientation}
    info.setdefault("qa", {}).setdefault("checks_not_run", list(PV.QA_NOT_RUN))
    info.setdefault("validation", dict(PV.VALIDATION))          # a record of an earlier version gains the state
    info["mask_variant"] = "unnumbered_unsided" if unsided else "unnumbered"
    info.pop("superseded_by", None)             # a withdrawn map supersedes nothing, and is superseded by nothing
    info.pop("superseded_by_event", None)
    info.pop("superseded_by_sha256", None)
    info["numbers_withdrawn"] = {"analyze": "the analysis blocked what predict's checks had cleared",
                                 "migrate": "the age the migration wrote (unverified, unreadable or a minor's) "
                                            "blocked what predict's checks had cleared"}.get(
        who, "the doctor's new age blocked what predict's checks had cleared")
    # a copy of the array, not a view: the image read here is not kept alive (a view into a freed buffer reads noise)
    kept_numbers = not own and labels_path.is_file() and \
        bool(L.numbered_values(np.unique(sitk.GetArrayFromImage(sitk.ReadImage(str(labels_path))))))
    if not own:
        if kept_numbers:
            info["labels_edited_after_predict"] = True  # kept, with its numbers: the record keeps predict's digest
    else:
        ((info.setdefault("provenance", {})).setdefault("inputs", {}))["labels_sha256"] = PV.image_digest(new)
    folder = labels_path.parent
    gone = remove_meshes(folder, stem)
    others = [q for q in folder.glob("*_segmentation.json") if q != seg_path]
    if not any(_numbered_record(q) for q in others):
        # the colour table is the folder's: another study's numbered map there keeps its colours (recheck m6)
        replace_text(folder / "dentalct_colors.ctbl", L.slicer_color_table(values=info["present"]))
    seg_tmp = seg_path.with_name(f".{seg_path.name}.tmp")
    seg_tmp.write_text(json_text(info), encoding="utf-8")     # the record ready before the map changes
    try:
        if own:
            replace_image(new, labels_path)
        os.replace(seg_tmp, seg_path)
    finally:
        seg_tmp.unlink(missing_ok=True)
    log(f"[{who}] rule 3.6 or an unconfirmed orientation, found only now: "
        + ("predict's mask and segmentation.json of this study lose their numbers too" if own else
           "predict's segmentation.json and colour table of this study lose their numbers too (the label map, edited "
           "after predict, is kept with its numbers: the doctor's work)" if kept_numbers else
           "predict's segmentation.json and colour table of this study lose their numbers too (the label map there "
           "holds none)" if labels_path.is_file() else
           "predict's segmentation.json and colour table of this study lose their numbers too (its label map is not "
           "there under predict's name)")
        + (f", and its {gone} mesh(es) are removed" if gone else ""))
    return True


def _unnumbered_record(old: dict, unsided: bool) -> tuple[list[int], dict]:
    """``present`` and ``volumes_mm3`` of predict's own map as its unnumbered variant gives them, from predict's
    record - for a map edited after predict (the doctor's, kept) or not there under predict's name (review m8)."""
    lut = L.UNSIDED_LUT if unsided else L.UNNUMBERED_LUT
    values = [v for v in (old.get("present") or [])
              if isinstance(v, int) and not isinstance(v, bool) and 0 < v < 256]  # numeric: a uint8 map's values
    present = sorted({int(lut[v]) for v in values} - {0})
    by_name = {L.label_name(v): v for v in range(1, 256)}
    volumes: dict = {}
    for name, mm3 in (old.get("volumes_mm3") or {}).items() if isinstance(old.get("volumes_mm3"), dict) else ():
        v = by_name.get(name)
        if v is None or not isinstance(mm3, (int, float)) or isinstance(mm3, bool) or not int(lut[v]):
            continue
        key = L.label_name(int(lut[v]))
        volumes[key] = round(volumes.get(key, 0) + mm3, 3)
    return present, volumes


def remove_meshes(folder, stem: str) -> int:
    """Remove the study's meshes from ``<folder>/meshes`` - exact names (``<stem>_<label>.stl``), never another
    study's whose name starts with this one; a linked meshes folder, or one that leads out of the folder, is not
    followed (recheck m6, m7).  Returns how many went."""
    folder = Path(folder)
    meshes = folder / "meshes"
    names = {f"{stem}_{L.label_name(v)}.stl" for v in range(1, 256)}
    linked = meshes.is_symlink() or (meshes.is_dir() and not meshes.resolve().is_relative_to(folder.resolve()))
    gone = sorted(m for m in meshes.iterdir() if m.name in names) if meshes.is_dir() and not linked else []
    for m in gone:
        m.unlink()
    return len(gone)


def _numbered_record(seg_path) -> bool:
    """Is this segmentation.json of a map with tooth numbers (another study's, in the same folder)?"""
    from .io import read_json

    try:
        doc = read_json(seg_path)
    except (ValueError, OSError, RecursionError):
        return False
    # an edited map kept with its numbers shares the colour table as a numbered map of predict's does (review m8)
    return isinstance(doc, dict) and (doc.get("mask_variant") == "fdi" or doc.get("labels_edited_after_predict") is True)


def mark_superseded(labels_path, by: str, event_id: str | None = None, sha256: str | None = None) -> bool:
    """The scan's numbering replaced the numbers of predict's map: its segmentation.json says so - the renumbered
    map's name, the event of the renumbering (the latest, when a renumbered map was renumbered again) and the
    renumbered map's digest, by which an analysis knows that map wherever it lies (second recheck of stages 2-3, S-1,
    m-4) - and ``dentalct meshes`` takes the renumbered map instead."""
    from .ids import strip_volume_name
    from .io import read_json, strip_volume_ext

    labels_path = Path(labels_path)
    seg_path = labels_path.with_name(f"{strip_volume_name(strip_volume_ext(labels_path.name))}_segmentation.json")
    if not seg_path.is_file():
        return False
    info = read_json(seg_path)
    info["superseded_by"] = by
    for key, value in (("superseded_by_event", event_id), ("superseded_by_sha256", sha256)):
        if value:
            info[key] = value
        else:
            info.pop(key, None)
    write_json(seg_path, info)
    return True


def unmark_superseded(seg_path, events: set, removed_map: Path | None) -> bool:
    """A renumbering's map was removed (an analysis that keeps other numbers - review of stages 2-3, recheck N2):
    predict's record no longer points to it, so that ``dentalct meshes`` takes predict's map again.  The mark goes
    when it names one of those renumbering ``events`` (the removed journal's, every earlier one it holds, those its
    fusion files named), or - a mark an earlier version wrote, without its event or its folder - when it names that
    map in predict's own folder: a map of that name removed elsewhere may be another renumbering's (second recheck of
    stages 2-3, m-3)."""
    from .io import read_json

    if seg_path is None or not Path(seg_path).is_file():
        return False
    seg_path = Path(seg_path)
    try:
        info = read_json(seg_path)
    except (ValueError, OSError, RecursionError):
        return False
    if not isinstance(info, dict) or not info.get("superseded_by"):
        return False
    marked = info.get("superseded_by_event")
    if marked:
        if marked not in events:
            return False
    elif removed_map is None or info["superseded_by"] != removed_map.name or \
            removed_map.parent.resolve() != seg_path.parent.resolve():
        return False
    for key in ("superseded_by", "superseded_by_event", "superseded_by_sha256"):
        info.pop(key, None)
    write_json(seg_path, info)
    return True


def config_digests(P, config=None) -> dict:
    """What the configuration in force was: thresholds.yaml (its sha256) and the device profiles."""
    from .qa import orientation as OQ

    return {"thresholds.yaml": P.sha256, "devices": OQ.profiles_digest(config)}


def check_config_of(seg_info: dict | None, P, config=None) -> None:
    """Refuse a predict record made under another configuration than the one in force: its mask, its tooth list
    and its blocks were decided by that one (phase 2, 2.5: the approved value is the one that acts)."""
    from .params import ConfigError

    if not seg_info:
        return
    got = ((seg_info.get("provenance") or {}).get("configs")) or {}
    if got != config_digests(P, config):
        raise ConfigError("the segmentation next to the label map was made under another configuration "
                          "(thresholds.yaml or the device profiles differ, or predict is older): run predict again "
                          "with the same --config")


def _unnumbered_image(lbl: sitk.Image, unsided: bool = False) -> sitk.Image:
    arr = sitk.GetArrayFromImage(lbl)
    out = sitk.GetImageFromArray((L.to_unnumbered_unsided(arr) if unsided else L.to_unnumbered(arr)).astype(np.uint8))
    out.CopyInformation(lbl)
    return out


def _without_numbers(info: dict) -> dict:
    """The record of ``segment`` and post-processing under rule 3.6: every field that names a tooth goes (the
    classes found, the per-tooth details of post-processing); the canal split stays, and so does the reason a pending
    cut-off gives for canal it removed - it names no tooth (recheck of stage 6, N5)."""
    out = {k: v for k, v in info.items() if k not in ("present", "postprocess", "teeth", "pulp", "volumes_mm3")}
    if "postprocess" in info:
        pp = info["postprocess"] or {}
        out["postprocess"] = {"canal": pp.get("canal"), "per_tooth_details": "withheld under rule 3.6 (they name teeth)"}
        pending = (pp.get("components") or {}).get("params_pending")
        if pending:
            out["postprocess"]["components"] = {"params_pending": list(pending)}
    return out
