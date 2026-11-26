"""Training data: labelled CBCT datasets -> one nnU-Net raw dataset in our label schema.

Every case carries its source and licence.  A *product* dataset accepts only sources whose licence,
or a written permission of their owners, allows commercial use; other sets (Teeth3DS-style
licences) can only go into a *personal* dataset, which gets a different dataset ID and name, so the
two never mix on disk.  ToothFairy3 is CC BY-NC-SA but used with the owners' permission.

Images are brought to LPS orientation (the trainer relies on it to switch off left-right mirroring)
and to the HU-like grey scale of ToothFairy; label maps are remapped name by name through
``labels.parse_label_name`` and checked anatomically (left canal left of the right canal, upper
teeth above lower ones or teeth above the canals, incisors in front of molars) so that a volume
whose header disagrees with its voxels cannot poison training.

ToothFairy3 is stored in a non-standard RPI orientation.  Its authors' ``fix_orientation.py`` flips
the voxel array axes 1 and 2 (y, x) of every image and label and keeps the header; the import does
the same (``Source.raw_flip_axes``) before anything else.  The anatomical check then runs as a
safety net (``fix_flips``) and the import log says how many cases it still had to fix.

On the real ToothFairy3 (October 2026) that safety net turned every case it could judge: after the
authors' fix front/back was reversed in 441 of 441 judged cases and up/down in 504 of 507, left/right
was right everywhere.  Cases anatomy cannot judge on some axis (a cropped volume without incisors,
one jaw only) therefore take the verdict of the other cases of their set (``_orientation_by_set``:
the same source and ID prefix, e.g. ``ToothFairy3P_``, at least ``training_set_vote.min_judged`` judged cases
and ``min_share`` of them agreeing), so the whole training set ends up in one orientation.

The numbers of the import and the split - the training grid, the fewest labelled voxels, the set vote, the split's
sizes and seed - are ``configs/thresholds.yaml``'s (``training_grid``, ``training_import``, ``training_set_vote``,
``training_split``; dental-ct audit of 17.11.2026, P1-11).
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import re
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import SimpleITK as sitk

from . import labels as L
from .io import is_volume_file, read_image, strip_volume_ext, write_image
from .params import Params, load_params
from .preprocess import check_label_orientation, default_reference, prepare_labels, prepare_volume


@dataclass(frozen=True)
class Source:
    key: str
    title: str
    licence: str
    commercial: bool
    share_alike: bool = False
    url: str = ""
    citation: str = ""
    permission: str = ""     # the licensor's answer beyond the licence text (goes into dataset.json)
    # voxel array axes (z, y, x numbering) flipped on every raw image and label, header kept: the
    # dataset authors' own orientation fix
    raw_flip_axes: tuple = ()


SOURCES: dict[str, Source] = {
    "toothfairy2": Source(
        "toothfairy2", "ToothFairy2", "CC BY-SA", True, True,
        "https://toothfairy2.grand-challenge.org/dataset",
        "Bolelli F. et al., Segmenting Maxillofacial Structures in CBCT Volumes, CVPR 2025; "
        "ToothFairy2 challenge (MICCAI 2024)",
        "The authors do not object to commercial use of a model trained on ToothFairy2 as described "
        "in our letter: the model runs on our servers; weights, data and derived labels are not "
        "shared (reply recorded 2026-10-28; see docs/licences.md)"),
    "toothfairy3": Source(
        "toothfairy3", "ToothFairy3", "CC BY-NC-SA 4.0", True, True,
        "https://ditto.ing.unimore.it/toothfairy3",
        "ToothFairy3 challenge (ODIN 2025, MICCAI 2025); dataset paper MICCAI 2026",
        "The clinic stated on 2026-10-28 that the dataset owners permit its use in the product (OQ32, answered "
        "2026-11-01); the record of the written permission (date, sender, scope, who it covers) belongs in "
        "docs/licences.md, and product weights are trained only when it is filled in (dentalct.licence_record)",
        # RPI -> LPS exactly as the authors' fix_orientation.py (ditto.ing.unimore.it/static/toothfairy3/)
        raw_flip_axes=(1, 2)),
    "clinic": Source("clinic", "Clinic CBCT archive (anonymised, patient consent)", "proprietary",
                     True),
    "synthetic": Source("synthetic", "Synthetic phantoms (tests only)", "generated", True),
}

PURPOSES = ("product", "personal")
DEFAULT_IDS = {("product", "v1"): 501, ("product", "v2-tf3"): 502, ("personal", "v1"): 601,
               ("personal", "v2-tf3"): 602}


class LicenceError(RuntimeError):
    pass


# ----------------------------------------------------------------------------------------------
# Reading source datasets
# ----------------------------------------------------------------------------------------------

@dataclass
class CaseFiles:
    case_id: str
    image: str
    label: str | None
    source: str
    label_map: dict[int, int | None] | None = None   # source value -> FDI-coded value
    meta: dict = field(default_factory=dict)


def find_dataset_root(path: str | Path) -> Path:
    """Folder that holds dataset.json (the given folder or a sub-folder, e.g. inside an extracted zip)."""
    path = Path(path)
    if (path / "dataset.json").exists():
        return path
    hits = sorted(path.rglob("dataset.json"), key=lambda p: len(p.parts))
    if not hits:
        raise FileNotFoundError(f"no dataset.json under {path}")
    return hits[0].parent


def read_nnunet_dataset(path: str | Path, source: str, v2: bool = False) -> list[CaseFiles]:
    """An nnU-Net v2 raw dataset folder (imagesTr, labelsTr, dataset.json) -> cases."""
    root = find_dataset_root(path)
    dj = json.loads((root / "dataset.json").read_text(encoding="utf-8"))
    ending = dj.get("file_ending", ".nii.gz")
    mapping = L.mapping_from_dataset_json(dj["labels"], v2=v2)
    images = sorted((root / "imagesTr").glob(f"*_0000{ending}"))
    if not images:
        raise FileNotFoundError(f"no imagesTr/*_0000{ending} in {root}")
    cases = []
    for img in images:
        cid = img.name[: -len(f"_0000{ending}")]
        lbl = root / "labelsTr" / f"{cid}{ending}"
        meta = {"fov": "full" if cid[:1].upper() == "F" else "partial" if cid[:1].upper() == "P"
                else "other" if cid[:1].upper() == "S" else ""}
        cases.append(CaseFiles(cid, str(img), str(lbl) if lbl.exists() else None, source, mapping,
                               meta))
    return cases


def read_segmentation(path: str | Path, v2: bool = False) -> tuple[sitk.Image, dict[int, int | None]]:
    """A label map and its value -> FDI mapping.

    * ``.seg.nrrd`` from 3D Slicer: segment names in the header decide the mapping;
    * any other volume: values are taken as FDI-coded already (our own convention).
    """
    p = Path(path)
    img = sitk.ReadImage(str(p))
    if p.name.lower().endswith(".seg.nrrd"):
        if img.GetDimension() != 3 or img.GetNumberOfComponentsPerPixel() != 1:  # numeric: three dimensions
            raise ValueError(f"{p.name}: overlapping segments (several layers); in 3D Slicer use "
                             "Segmentations > Export to label map, or remove the overlaps")
        mapping: dict[int, int | None] = {}
        i = 0
        while img.HasMetaDataKey(f"Segment{i}_Name"):
            name = img.GetMetaData(f"Segment{i}_Name")
            value = int(img.GetMetaData(f"Segment{i}_LabelValue")) if img.HasMetaDataKey(
                f"Segment{i}_LabelValue") else i + 1
            mapping[value] = L.parse_label_name(name, v2=v2)
            i += 1
        if not mapping:
            raise ValueError(f"{p.name}: no segment names in the header")
        return img, mapping
    arr = sitk.GetArrayViewFromImage(img)
    vals = [int(v) for v in np.unique(arr)]
    return img, {v: v for v in vals}


def read_clinic_labels(images_dir: str | Path, labels_dir: str | Path,
                       v2: bool = False) -> list[CaseFiles]:
    """Corrected clinic annotations: ``<ID>_cbct[N].nii.gz`` images and a label file whose name
    starts with the same stem (``<stem>.nii.gz``, ``<stem>_labels.nii.gz``, ``<stem>.seg.nrrd``)."""
    images_dir, labels_dir = Path(images_dir), Path(labels_dir)
    label_files = [p for p in labels_dir.rglob("*") if p.is_file() and is_volume_file(p)]
    cases = []
    for img in sorted(p for p in images_dir.iterdir() if p.is_file() and is_volume_file(p)):
        stem = strip_volume_ext(img.name)
        cand = [p for p in label_files if strip_volume_ext(p.name) in (stem, f"{stem}_labels",
                                                                       f"{stem}_seg", f"{stem}-label")]
        if not cand:
            continue
        cases.append(CaseFiles(stem, str(img), str(cand[0]), "clinic", None, {}))
    return cases


# ----------------------------------------------------------------------------------------------
# Converting one case
# ----------------------------------------------------------------------------------------------

# Sources whose volumes are already in Hounsfield units: they define the reference grey scale
HU_SOURCES = {"toothfairy2", "toothfairy3"}


# Public datasets are exported the same way within one scanner subset, so a front/back or up/down
# flip that anatomy found in (nearly) every case it could judge holds for the cases it could not.
SET_VOTE_SOURCES = {"toothfairy2", "toothfairy3", "synthetic"}
FROM_REGISTRY = "registry"      # a default that the import takes from configs/thresholds.yaml
LPS_AXIS = {"si_flipped": 0, "ap_flipped": 1, "lr_flipped": 2}   # (z, y, x) array of an LPS volume


def case_set(case_id: str) -> str:
    """The subset of a public dataset a case belongs to: its ID without the trailing number
    (``ToothFairy3P_0123`` -> ``ToothFairy3P_``)."""
    return re.sub(r"\d+$", "", str(case_id))


def _flag_list(row: dict) -> list[str]:
    return [p for p in str(row.get("flags") or "").split(";") if p]


def _flag_axes(flags: list[str], kind: str) -> set[str]:
    """Axes named by the flags of one kind (``flipped:``, ``unsure:``, ``set_flipped:``)."""
    out: set[str] = set()
    for p in flags:
        if p.startswith(kind):
            out.update(a for a in p[len(kind):].split("+") if a)
    return out


def _flip_written_case(job: tuple) -> str:
    """Flip the written image and label of one case along LPS array axes (header kept)."""
    image_path, label_path, axes = job
    for p in (image_path, label_path):
        im = sitk.ReadImage(p)
        arr = np.ascontiguousarray(np.flip(sitk.GetArrayFromImage(im), axis=tuple(axes)))
        out = sitk.GetImageFromArray(arr)
        out.CopyInformation(im)
        write_image(out, p)
    return image_path


def _orientation_by_set(ok_rows: list[dict], out: Path, workers: int, log, P: Params | None = None) -> list[str]:
    """Cases anatomy could not judge on an axis take the verdict of their set (see the module
    docstring); returns lines for the import log.  Rows get ``set_flipped:<axis>`` flags, so a
    re-run never flips a case twice."""
    P = P or load_params()
    vote = P["training_set_vote"]
    min_judged, min_share = int(vote["min_judged"]), float(vote["min_share"])
    groups: dict[tuple[str, str], list[dict]] = {}
    for r in ok_rows:
        if r.get("source") in SET_VOTE_SOURCES:
            groups.setdefault((str(r["source"]), case_set(r["case_id"])), []).append(r)
    todo: dict[str, list[str]] = {}
    notes: list[str] = []
    for (_, name), rows in sorted(groups.items()):
        for ax in LPS_AXIS:
            judged = [r for r in rows if ax not in _flag_axes(_flag_list(r), "unsure:")]
            pending = [r for r in rows if ax in _flag_axes(_flag_list(r), "unsure:")
                       and ax not in _flag_axes(_flag_list(r), "set_flipped:")]
            if not pending:
                continue
            short = ax.replace("_flipped", "")
            if len(judged) < min_judged:
                notes.append(f"{name} {short}: only {len(judged)} judged cases in the set - "
                             f"{len(pending)} unjudged kept as the header says")
                continue
            flipped = sum(1 for r in judged if ax in _flag_axes(_flag_list(r), "flipped:"))
            if flipped >= min_share * len(judged):
                for r in pending:
                    r["flags"] = ";".join(_flag_list(r) + [f"set_flipped:{ax}"])
                    todo.setdefault(r["case_id"], []).append(ax)
                notes.append(f"{name} {short}: {len(pending)} unjudged cases flipped like the set "
                             f"(anatomy flipped {flipped} of {len(judged)} judged cases)")
            elif flipped > (1 - min_share) * len(judged):
                notes.append(f"{name} {short}: judged cases disagree ({flipped} of {len(judged)} "
                             f"flipped) - {len(pending)} unjudged kept as the header says")
    # a written case may sit in imagesTs or imagesExcluded since make_splits (review of stage 5, minor 1)
    jobs = [tuple(str(f) for f in _case_files(out, cid, case_location(out, cid) or "Tr"))
            + (sorted(LPS_AXIS[a] for a in axes),) for cid, axes in sorted(todo.items())]
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(min(workers, len(jobs))) as ex:
            list(ex.map(_flip_written_case, jobs, chunksize=1))
    else:
        for j in jobs:
            _flip_written_case(j)
    return notes


def flip_raw(img: sitk.Image, axes) -> sitk.Image:
    """Flip voxel array axes ((z, y, x) numbering) and keep the header - what the ToothFairy3
    authors' fix_orientation.py does to every image and label."""
    if not axes:
        return img
    out = sitk.GetImageFromArray(np.ascontiguousarray(np.flip(sitk.GetArrayFromImage(img),
                                                              axis=tuple(axes))))
    out.CopyInformation(img)
    return out


def _convert_case(job: tuple) -> dict:
    (case_d, out_images, out_labels, schema_name, ignore_value, fix_flips, min_fg_voxels,
     reference, target_spacing) = job
    case = CaseFiles(**case_d)
    t0 = time.time()
    row = {"case_id": case.case_id, "source": case.source, "ok": False, "reason": "",
           "flags": "", **case.meta}
    try:
        from .preprocess import intensity_landmarks, detect_padding_value
        schema = L.get_schema(schema_name)
        v2 = schema_name != "v1"
        raw_flip = tuple(SOURCES[case.source].raw_flip_axes) if case.source in SOURCES else ()
        img = flip_raw(read_image(case.image), raw_flip)
        row["voxel_sha256"], row["voxel_sha256_of"] = lps_voxel_sha256(img), HASH_OF
        is_hu = case.source in HU_SOURCES
        P = load_params()
        grid = P["training_grid"]
        # ``target_spacing`` None: the native grid; volumes finer than resample_below_factor x the grid are resampled
        prep = prepare_volume(img, reference=reference, standardize=not is_hu,
                              min_spacing=target_spacing * float(grid["resample_below_factor"]) if target_spacing
                              else None, target_spacing=target_spacing, P=P)
        if is_hu:
            arr = sitk.GetArrayViewFromImage(prep.image)
            pad = detect_padding_value(np.asarray(arr), P)
            lm = intensity_landmarks(np.asarray(arr), (np.asarray(arr) != pad) if pad is not None else None, P)
            row.update(air=lm["air"], soft=lm["soft"], p995=lm["p995"])
        if case.label is None:
            raise ValueError("no label file")
        if case.label_map is None:
            lbl_img, mapping = read_segmentation(case.label, v2=v2)
        else:
            lbl_img, mapping = sitk.ReadImage(case.label), case.label_map
        lbl_img = flip_raw(lbl_img, raw_flip)
        mm = sitk.MinimumMaximumImageFilter()
        mm.Execute(lbl_img)
        if mm.GetMinimum() < 0 or mm.GetMaximum() > 255:  # numeric: the uint8 range of a label map
            raise ValueError(f"label values outside 0..255 ({mm.GetMinimum()}..{mm.GetMaximum()})")
        lbl_img = prepare_labels(lbl_img, prep.image)
        src = sitk.GetArrayFromImage(lbl_img).astype(np.int64)
        present = [int(v) for v in np.unique(src) if v != 0]
        unknown = [v for v in present if v not in mapping and v != ignore_value]
        if unknown:
            raise ValueError(f"label values not in the label list: {unknown}")
        fdi = L.remap(src, mapping, ignore_value=255, unmapped="background")  # numeric: the map's ignore value
        if ignore_value is not None:
            fdi = np.where(src == ignore_value, 255, fdi).astype(np.uint8)
        extra = schema.unknown_values(np.where(fdi == 255, 0, fdi))  # numeric: 255 is the ignore value of the map
        flags = []
        if extra:
            # classes outside the schema (e.g. pulp in a v1 dataset) are a mapping error
            raise ValueError(f"values outside schema {schema.name}: {extra}")
        orient = check_label_orientation(fdi, prep.image, P)
        bad = [k for k, v in orient.items() if v]
        unsure = [k for k, v in orient.items() if v is None]
        if unsure:              # anatomy cannot judge this axis: the header (and raw fix) decide
            flags.append("unsure:" + "+".join(unsure))
        if bad:
            if not fix_flips:
                raise ValueError(f"anatomy contradicts the header orientation: {bad}")
            from .preprocess import flip_axes
            arr = flip_axes(sitk.GetArrayFromImage(prep.image), orient)
            fdi = flip_axes(fdi, orient)
            fixed = sitk.GetImageFromArray(arr)
            fixed.CopyInformation(prep.image)
            prep.image = fixed
            flags.append("flipped:" + "+".join(bad))
        n_fg = int(((fdi > 0) & (fdi < 255)).sum())  # numeric: 255 is the ignore value of the map
        if n_fg < min_fg_voxels:
            raise ValueError(f"almost empty label map ({n_fg} voxels)")
        idx = schema.to_index(fdi, ignore_value=255 if ignore_value is not None else None)  # numeric: ignore label
        out_arr = np.round(sitk.GetArrayFromImage(prep.image)).astype(np.int16)
        out_img = sitk.GetImageFromArray(out_arr)
        out_img.CopyInformation(prep.image)
        out_lbl = sitk.GetImageFromArray(idx)
        out_lbl.CopyInformation(prep.image)
        write_image(out_img, Path(out_images) / f"{case.case_id}_0000.nii.gz")
        write_image(out_lbl, Path(out_labels) / f"{case.case_id}.nii.gz")
        teeth = [v for v in np.unique(fdi) if L.is_tooth(v)]
        row.update(ok=True, n_teeth=len(teeth), teeth=" ".join(str(int(t)) for t in teeth),
                   spacing=";".join(f"{s:.3f}" for s in prep.image.GetSpacing()),
                   size=";".join(str(s) for s in prep.image.GetSize()),
                   intensity=prep.info.get("intensity", {}).get("method", ""),
                   flags=";".join(flags + prep.info.get("warnings", [])),
                   seconds=round(time.time() - t0, 1))
    except Exception as exc:  # noqa: BLE001
        row.update(ok=False, reason=f"{type(exc).__name__}: {exc}",
                   trace=traceback.format_exc(limit=3)[-600:])  # numeric: the log's lines and characters
    return row


# ----------------------------------------------------------------------------------------------
# Building the nnU-Net dataset
# ----------------------------------------------------------------------------------------------

def dataset_folder_name(dataset_id: int, purpose: str, schema_name: str) -> str:
    if purpose not in PURPOSES:
        raise ValueError(f"purpose must be one of {PURPOSES}")
    tag = "DentalCT" if purpose == "product" else "DentalCTpersonal"
    return f"Dataset{dataset_id:03d}_{tag}{re.sub(r'[^A-Za-z0-9]', '', schema_name)}"


def check_licences(cases: list[CaseFiles], purpose: str) -> None:
    """A product dataset takes only sources whose licence or owners allow a commercial model - and, for a source whose
    licence alone does not (ToothFairy3), only when the record of the owners' written permission is filled in
    docs/licences.md (dental-ct audit of 17.11.2026, P2-07; the pod script asks the same before it starts)."""
    if purpose == "personal":
        return
    from . import licence_record as LR

    bad = sorted({c.source for c in cases if not SOURCES[c.source].commercial})
    if bad:
        raise LicenceError(
            f"sources {bad} do not allow commercial use and cannot go into a product dataset; "
            "use --purpose personal (separate dataset ID and folders)")
    for src in sorted({c.source for c in cases} & set(LR.RECORDS)):
        missing = LR.missing_fields(src)
        if missing:
            raise LicenceError(
                f"{src}: the record of the owners' written permission is not filled in {LR.default_path().name} "
                f"({', '.join(missing)}): no product dataset until it is - use --purpose personal")


def build_dataset(cases: list[CaseFiles], raw_root: str | Path, purpose: str,
                  dataset_id: int | None = None, schema_name: str = "v1",
                  workers: int = 4, ignore_value: int | None = None, fix_flips: bool = False,  # numeric: processes
                  target_spacing: float | None | str = FROM_REGISTRY, min_fg_voxels: int | str = FROM_REGISTRY,
                  log=print) -> dict:
    """Write ``<raw_root>/DatasetXXX_.../{imagesTr,labelsTr,dataset.json,manifest.csv}``.

    Volumes of HU sources (ToothFairy) are kept as they are and define the reference grey scale
    (median air / soft-tissue / dense landmarks, stored in dataset.json for inference); other
    volumes (clinic) are mapped onto that reference.  Re-running adds or replaces cases; cases
    already converted are skipped unless their source file changed.
    """
    check_licences(cases, purpose)
    L.get_schema(schema_name)
    P = load_params()
    if target_spacing == FROM_REGISTRY:        # None: the native grid
        target_spacing = float(P["training_grid"]["spacing_mm"])
    if min_fg_voxels == FROM_REGISTRY:
        min_fg_voxels = int(P["training_import"]["min_foreground_voxels"])
    dataset_id = dataset_id or DEFAULT_IDS.get((purpose, schema_name),
                                               501 if purpose == "product" else 601)  # numeric: dataset IDs
    out = Path(raw_root) / dataset_folder_name(dataset_id, purpose, schema_name)
    (out / "imagesTr").mkdir(parents=True, exist_ok=True)
    (out / "labelsTr").mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.csv"
    old = {}
    if manifest_path.exists():
        with open(manifest_path, newline="", encoding="utf-8") as fh:
            old = {r["case_id"]: r for r in csv.DictReader(fh)}

    def stamp(c: CaseFiles) -> str:
        st = [os.stat(c.image)] + ([os.stat(c.label)] if c.label else [])
        return ";".join(f"{s.st_size}:{int(s.st_mtime)}" for s in st)

    old_dj = {}
    if (out / "dataset.json").exists():
        old_dj = json.loads((out / "dataset.json").read_text(encoding="utf-8"))
    rows, todo = [], []
    for c in cases:
        prev = old.get(c.case_id)
        # a case make_splits moved out of labelsTr (a test case, a copy of one) is converted already
        where = case_location(out, c.case_id)
        if prev and prev.get("ok") == "True" and prev.get("stamp") == stamp(c) and where:
            if prev.get("voxel_sha256_of") != HASH_OF:      # a manifest of an earlier version: hashed from the source
                raw_flip = tuple(SOURCES[c.source].raw_flip_axes) if c.source in SOURCES else ()
                prev["voxel_sha256"] = lps_voxel_sha256(flip_raw(read_image(c.image), raw_flip))
                prev["voxel_sha256_of"] = HASH_OF
            rows.append(prev)
        else:
            todo.append(c)
    by_id = {c.case_id: c for c in cases}
    t0 = time.time()

    def run(batch: list[CaseFiles], reference: dict | None, what: str):
        jobs = [(asdict(c), str(out / "imagesTr"), str(out / "labelsTr"), schema_name,
                 ignore_value, fix_flips, min_fg_voxels, reference, target_spacing) for c in batch]
        if not jobs:
            return
        log(f"[dataset] {out.name}: converting {len(jobs)} {what} cases with {workers} workers")
        results = []
        if workers > 1 and len(jobs) > 1:
            with ProcessPoolExecutor(workers) as ex:
                for i, r in enumerate(ex.map(_convert_case, jobs, chunksize=1), 1):
                    results.append(r)
                    if i % 20 == 0 or i == len(jobs):  # numeric: a progress line every 20 cases (log)
                        log(f"[dataset] {i}/{len(jobs)} {what} ({time.time() - t0:.0f} s)")
        else:
            for i, j in enumerate(jobs, 1):
                results.append(_convert_case(j))
                if i % 20 == 0 or i == len(jobs):  # numeric: a progress line every 20 cases (log)
                    log(f"[dataset] {i}/{len(jobs)} {what} ({time.time() - t0:.0f} s)")
        for r in results:
            r["stamp"] = stamp(by_id[r["case_id"]])
            rows.append(r)

    for key in sorted({c.source for c in todo}):
        axes = SOURCES[key].raw_flip_axes if key in SOURCES else ()
        if axes:
            log(f"[dataset] {key}: the authors' orientation fix applied to every case first "
                f"(voxel axes {tuple(axes)} flipped, header kept, as their fix_orientation.py)")
    # 1) HU sources define the reference grey scale
    run([c for c in todo if c.source in HU_SOURCES], None, "HU-reference")

    def med(key):
        vals = [float(r[key]) for r in rows if str(r.get("ok")) == "True" and r.get(key) not in
                (None, "", "None")]
        return float(np.median(vals)) if vals else None
    reference = {"air": med("air"), "soft": med("soft"), "p995": med("p995")}
    if reference["air"] is None or reference["soft"] is None:
        # the registry's reference, never a copy of its numbers (the review of stage 6, S3: one was written here)
        reference = (old_dj.get("dentalct", {}).get("intensity_reference")
                     or {**default_reference(P), "p995": None})
    # 2) everything else is mapped onto it
    run([c for c in todo if c.source not in HU_SOURCES], reference, "standardised")

    ok = [r for r in rows if str(r.get("ok")) == "True"]
    failed = [r for r in rows if str(r.get("ok")) != "True"]
    for r in failed:
        for d in SPLIT_FOLDERS:
            for sub, name in ((f"images{d}", f"{r['case_id']}_0000.nii.gz"), (f"labels{d}", f"{r['case_id']}.nii.gz")):
                (out / sub / name).unlink(missing_ok=True)
    set_notes = _orientation_by_set(ok, out, workers, log, P) if fix_flips else []
    cols = ["case_id", "source", "ok", "fov", "n_teeth", "teeth", "spacing", "size", "intensity",
            "air", "soft", "p995", "flags", "reason", "seconds", "stamp", "voxel_sha256", "voxel_sha256_of"]
    with open(manifest_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["case_id"]))

    schema = L.get_schema(schema_name)
    sources = sorted({str(r["source"]) for r in ok})
    dj = {
        "channel_names": {"0": "CT"},
        "labels": schema.nnunet_labels(with_ignore=ignore_value is not None),
        "numTraining": len(ok),
        "file_ending": ".nii.gz",
        "name": out.name,
        "description": f"dental-ct {purpose} dataset, label schema {schema.name}",
        "dentalct": {
            "purpose": purpose, "schema": schema.name,
            "fdi_values": list(schema.values),
            "sources": {s: asdict(SOURCES[s]) for s in sources},
            "orientation": "LPS; array axis 2 (x) = patient right -> left",
            "intensity_reference": reference,
            "spacing_mm": target_spacing,
            "created": time.strftime("%Y-%m-%d %H:%M"),
        },
    }
    (out / "dataset.json").write_text(json.dumps(dj, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"[dataset] done: {len(ok)} ok, {len(failed)} failed -> {out}")
    dups = duplicate_groups(ok)
    if dups:
        shown = "; ".join("=".join(g) for g in dups[:20])  # numeric: the first 20 groups, in a log line (format)
        log(f"[dataset] exact duplicates (the same voxels): {len(dups)} group(s) - each goes whole to one part of the "
            "split, and the copies of a test case leave training: " + shown)
        flips = {r["case_id"]: sorted(f for f in _flag_list(r) if f.startswith(("flipped:", "set_flipped:")))
                 for r in ok}
        for g in dups:
            if len({tuple(flips[c]) for c in g}) > 1:  # numeric: one orientation fix for one scan
                log("[dataset] exact duplicates with different orientation fixes - check them: "
                    + "; ".join(f"{c} ({' '.join(flips[c]) or 'none'})" for c in g))
    else:
        log(f"[dataset] exact duplicates (the same voxels): none among {len(ok)} cases")
    counts: dict[str, dict[str, int]] = {"flipped:": {}, "set_flipped:": {}, "unsure:": {}}
    for r in ok:
        fl = _flag_list(r)
        for kind, c in counts.items():
            axes = _flag_axes(fl, kind)
            if kind == "unsure:":
                axes -= _flag_axes(fl, "set_flipped:")
            for ax in axes:
                c[ax] = c.get(ax, 0) + 1

    def axes_text(c):
        return ", ".join(f"{k.replace('_flipped', '')} in {v} of {len(ok)} cases" for k, v in sorted(c.items()))
    if counts["flipped:"]:
        log("[dataset] orientation fixed by anatomy (header disagreed with voxels): "
            + axes_text(counts["flipped:"]))
    else:
        log(f"[dataset] orientation: anatomy agrees with the header in all {len(ok)} cases")
    if counts["set_flipped:"]:
        log("[dataset] anatomy could not judge, flipped like the rest of their set: "
            + axes_text(counts["set_flipped:"]))
    if counts["unsure:"]:
        log("[dataset] anatomy could not judge (kept as the header says): " + axes_text(counts["unsure:"]))
    for note in set_notes:
        log(f"[dataset]   by set: {note}")
    for r in failed[:10]:  # numeric: the first ones only, in a log line (format)
        log(f"   failed {r['case_id']}: {r.get('reason', '')}")
    return {"folder": str(out), "ok": len(ok), "failed": len(failed),
            "failed_cases": [(r["case_id"], r.get("reason", "")) for r in failed]}


# ----------------------------------------------------------------------------------------------
# Exact duplicates and splits (phase 4, sections 3-4: deduplication -> split -> sealed test -> training)
# ----------------------------------------------------------------------------------------------

HASH_OF = "lps_int16"          # what voxel_sha256 of a manifest row was taken of (a column of the manifest)
SPLIT_FOLDERS = ("Tr", "Ts", "Excluded")       # imagesTr/labelsTr: training; Ts: the test list; Excluded: its copies


HASH_SLAB_VOXELS = 1 << 22      # numeric: voxels per piece of voxel_sha256 - its memory does not grow with the volume
_INT16 = np.iinfo(np.int16)


def _int16_piece(a: np.ndarray) -> np.ndarray:
    """A piece of a volume as C-ordered int16: floats rounded to the nearest integer (half to even, NaN as 0), values
    outside int16 clipped.  Only the piece is copied."""
    if a.dtype == np.int16:
        return np.ascontiguousarray(a)
    if a.dtype == np.bool_ or a.dtype in (np.int8, np.uint8):
        return np.ascontiguousarray(a, dtype=np.int16)
    if np.issubdtype(a.dtype, np.floating):
        a = np.clip(np.nan_to_num(np.round(a), copy=False, nan=0.0), _INT16.min, _INT16.max)
    elif np.issubdtype(a.dtype, np.unsignedinteger):
        a = np.minimum(a, _INT16.max)
    else:
        a = np.clip(a, _INT16.min, _INT16.max)
    return np.ascontiguousarray(a.astype(np.int16))


def voxel_sha256(arr: np.ndarray) -> str:
    """sha256 of a voxel array as int16 (floats rounded, values outside int16 clipped) and of its shape: two cases with
    the same one are the same scan.  Hashed piece by piece along the first axis - the same bytes as the whole array in
    C order - so the hash needs a few MB whatever the volume and its type, not a float64 copy of it (review of stage 5
    of the audit, recheck R3).  ``arr`` may be a view."""
    a = np.asarray(arr)
    h = hashlib.sha256(np.asarray(a.shape, dtype=np.int64).tobytes())
    if a.ndim == 0:
        h.update(_int16_piece(a.reshape(1)).tobytes())
        return h.hexdigest()
    step = max(1, HASH_SLAB_VOXELS // max(1, int(np.prod(a.shape[1:]))))
    for i in range(0, a.shape[0], step):
        h.update(_int16_piece(a[i:i + step]).tobytes())
    return h.hexdigest()


def lps_voxel_sha256(img: sitk.Image) -> str:
    """:func:`voxel_sha256` of a volume as read (after the authors' raw fix), brought to LPS by permuting and flipping
    axes only - no resampling and no orientation fix of ours: phase 4, section 3.2, step 2 ("sha256 of the voxel array
    after bringing it to LPS and one data type"), so that copies imported with other settings or fixed differently
    still match (review of stage 5 of the dental-ct audit of 17.11.2026, F8).  Near duplicates (step 3) and the same
    patient in another scan (step 4) need the methods of those steps: not here.  A volume already in LPS is hashed
    from a view of its own voxels; any other is reoriented once (one copy of the volume, in its own type)."""
    code = sitk.DICOMOrientImageFilter.GetOrientationFromDirectionCosines(img.GetDirection())
    lps = img if code == "LPS" else sitk.DICOMOrient(img, "LPS")
    view = sitk.GetArrayViewFromImage(lps)       # ``lps`` stays referenced while the view is read
    digest = voxel_sha256(view)
    del view
    return digest


def duplicate_groups(rows: list[dict]) -> list[list[str]]:
    """Case IDs that share one voxel hash (sorted groups of two or more)."""
    by: dict[str, list[str]] = {}
    for r in rows:
        if r.get("voxel_sha256"):
            by.setdefault(r["voxel_sha256"], []).append(r["case_id"])
    return sorted(sorted(g) for g in by.values() if len(g) > 1)


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):  # numeric: read buffer
            h.update(chunk)
    return h.hexdigest()


def _case_files(folder: Path, cid: str, d: str) -> tuple[Path, Path]:
    return folder / f"images{d}" / f"{cid}_0000.nii.gz", folder / f"labels{d}" / f"{cid}.nii.gz"


def case_location(folder: Path, cid: str) -> str | None:
    """Where a converted case is now: "Tr", "Ts" or "Excluded" (imagesTr first: a conversion writes there)."""
    return next((d for d in SPLIT_FOLDERS if _case_files(folder, cid, d)[1].exists()), None)


def _place_case(folder: Path, cid: str, dst: str) -> None:
    """Put a case's image and label into ``images<dst>`` / ``labels<dst>`` and leave no copy elsewhere: nnU-Net plans
    and normalises on every case in imagesTr.  A copy in imagesTr is the newest (a conversion writes there): it wins."""
    src = case_location(folder, cid)
    if src is None:
        return
    for a, b in zip(_case_files(folder, cid, src), _case_files(folder, cid, dst)):
        if a != b and a.exists():
            b.parent.mkdir(parents=True, exist_ok=True)
            a.replace(b)
    for d in SPLIT_FOLDERS:
        if d != dst:
            for f in _case_files(folder, cid, d):
                f.unlink(missing_ok=True)


def make_splits(dataset_folder: str | Path, n_val: int | None = None, val_full_fov: int | None = None,
                test_ids: list[str] | None = None, seed: int | None = None, test_list_sha256: str | None = None,
                log=None, P: Params | None = None) -> dict:
    """Validation cases for nnU-Net fold 0 (stratified by field of view) and the held-out test list (S-INT of phase 4).

    Test cases never appear in train or val, and they leave ``imagesTr`` / ``labelsTr`` for ``imagesTs`` / ``labelsTs``:
    nnU-Net plans and normalises on every case in imagesTr, so a test case left there would shape the model (A55: the
    product model is trained without S-INT).  Exact duplicates (same voxel hash) count as one case: a group goes whole
    to train or to val, and the copies of a test case leave training (``imagesExcluded``) while the test stays as it is
    (phase 4, section 3.2).  A test ID the dataset does not hold is refused: a sealed list does not lose cases quietly.
    Afterwards imagesTr holds exactly train and val: a file of no case of the manifest goes to imagesExcluded.
    """
    log = log or (lambda *a: None)
    P = P or load_params()
    split = P["training_split"]          # the defaults: configs/thresholds.yaml (P1-11)
    n_val = int(split["n_val"]) if n_val is None else n_val
    val_full_fov = int(split["n_val_full_fov"]) if val_full_fov is None else val_full_fov
    seed = int(split["seed"]) if seed is None else seed
    if test_ids is not None and not test_ids:
        # a list was given and names no case: refused, never taken for "no list" (review of stage 5, recheck R2)
        raise ValueError("the test list holds no case ID: a test list names at least one case (no list: test_ids=None)")
    folder = Path(dataset_folder)
    with open(folder / "manifest.csv", newline="", encoding="utf-8") as fh:
        every = list(csv.DictReader(fh))
    rows = [r for r in every if r.get("ok") == "True"]
    ok_ids = {r["case_id"] for r in rows}
    wanted = sorted(set(test_ids or []))
    missing = [c for c in wanted if c not in ok_ids]
    if missing:
        # how many, not which: the list is checked against manifest.csv by whoever made it (no IDs into logs that go
        # to the chat when a run fails)
        failed = set(missing) & {r["case_id"] for r in every}
        raise ValueError(f"{len(missing)} of the {len(wanted)} case(s) of the test list are not in the dataset"
                         + (f" ({len(failed)} failed to import)" if failed else "")
                         + ": compare the list with manifest.csv")
    previous = {}
    if (folder / "splits.json").exists():
        previous = json.loads((folder / "splits.json").read_text(encoding="utf-8"))
    if previous.get("test") and not wanted:
        log(f"[splits] the previous split held out {len(previous['test'])} test case(s) (list sha256 "
            f"{previous.get('test_list_sha256')}); this one holds out none - they go back to training")
    test = wanted
    groups = duplicate_groups(rows)
    unit_of = {c: tuple(g) for g in groups for c in g}
    excluded = sorted({c for g in groups if set(g) & set(test) for c in g if c not in test})
    same_in_test = [g for g in groups if len(set(g) & set(test)) > 1]  # numeric: two copies in the test list
    if same_in_test:
        log(f"[splits] {len(same_in_test)} scan(s) appear more than once in the test list (exact duplicates)")
    pool = [r for r in rows if r["case_id"] not in test and r["case_id"] not in excluded]
    units: dict[tuple, dict] = {}
    for r in pool:
        units.setdefault(unit_of.get(r["case_id"], (r["case_id"],)), r)
    rng = random.Random(seed)
    full = sorted(u for u, r in units.items() if r.get("fov") == "full")
    other = sorted(u for u, r in units.items() if r.get("fov") != "full")
    rng.shuffle(full)
    rng.shuffle(other)
    n_full = min(val_full_fov, max(0, len(full) // int(split["full_fov_val_one_in"])), n_val)
    val_units = full[:n_full] + other[: max(0, n_val - n_full)]
    if len(units) - len(val_units) < 2:  # numeric: nnU-Net needs two training cases
        val_units = val_units[: max(0, len(units) - 2)]  # numeric: nnU-Net needs two training cases
    val = sorted(c for u in val_units for c in u)
    train = sorted({r["case_id"] for r in pool} - set(val))
    for cid in train + val:
        _place_case(folder, cid, "Tr")
    for cid in test:
        _place_case(folder, cid, "Ts")
    for cid in excluded:
        _place_case(folder, cid, "Excluded")
    # imagesTr holds exactly train and val (review of stage 5, minor 1): anything else there would be planned on
    stray = sorted(p.name[: -len("_0000.nii.gz")] for p in (folder / "imagesTr").glob("*_0000.nii.gz")
                   if p.name[: -len("_0000.nii.gz")] not in set(train) | set(val))
    for cid in stray:
        for a, b in zip(_case_files(folder, cid, "Tr"), _case_files(folder, cid, "Excluded")):
            if a.exists():
                b.parent.mkdir(parents=True, exist_ok=True)
                a.replace(b)
    if stray:
        log(f"[splits] {len(stray)} file(s) in imagesTr belong to no case of the split: moved to imagesExcluded")
    dj_path = folder / "dataset.json"
    if dj_path.exists():
        dj = json.loads(dj_path.read_text(encoding="utf-8"))
        dj["numTraining"] = len(list((folder / "imagesTr").glob("*_0000.nii.gz")))
        dj_path.write_text(json.dumps(dj, indent=2, ensure_ascii=False), encoding="utf-8")
    splits = {"train": train, "val": val, "test": test, "excluded_duplicates_of_test": excluded,
              "duplicate_groups": groups, "seed": seed, "test_list_sha256": test_list_sha256}
    (folder / "splits.json").write_text(json.dumps(splits, indent=1), encoding="utf-8")
    return splits


def write_nnunet_splits(dataset_folder: str | Path, preprocessed_folder: str | Path) -> Path:
    """nnU-Net reads ``splits_final.json`` from the preprocessed folder; one fold (0)."""
    s = json.loads((Path(dataset_folder) / "splits.json").read_text())
    p = Path(preprocessed_folder) / "splits_final.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps([{"train": s["train"], "val": s["val"]}], indent=1))
    return p
