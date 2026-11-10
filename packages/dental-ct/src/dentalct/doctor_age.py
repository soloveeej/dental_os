"""The doctor's age of a study (the user's proposal of 08.11.2026).

Where the header gives no age that reads - the sidecar's ``age_status`` is ``unknown``, ``unreadable`` or
``unverified`` - the doctor may give the age at the study, when confirming the orientation
(``dentalct confirm-orientation <volume> --by <ID> --age 15Y``) or on its own (``dentalct confirm-age``).  The record
``<ID>_age.json`` lies next to the volume and binds to its voxels like the orientation confirmation (``predict``
extends it to the volume it writes, ``derived``, when the doctor's age decided there); it names the doctor's ID,
role and the event, holds no date, and never overrides an age that read from the header.  With it the dentition
check has an age: a minor's blocks the numbering by rule 3.6, an adult's lifts the block of an unreadable or
unverified age (the image signs still decide what they decide for an adult).  A recorded age changes only with
``--replace-age``.  predict notes next to the volume the folders it wrote to (``<ID>_predict_outputs.json``,
relative to the volume's folder), and a new age of the doctor - replacing one, or the first given after predict -
reaches them as an age that arrives late reaches analyze (the user's decision of 09.11.2026): each folder gets the
new record for its image, and where the new age blocks what predict's verdict there did not (an adult's age
replaced by a child's), predict's numbers are withdrawn there and the analysis files of the folder go (analyze
again).  Folders not found are named; copies moved elsewhere are not updated, and the console says so.  Whatever
fails in a folder is named by the type of the error only, and the same age given again finishes it: the analysis
files go first and predict's record of the withdrawal last (recheck N1, N2).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import volmeta

SCHEMA = "ct_doctor_age.v1"
ROLES = ("doctor",)
OUTPUTS_SCHEMA = "ct_predict_outputs.v1"
# what analyze writes next to predict's files when it runs into the same folder (run does): it goes when the doctor's
# age withdraws predict's numbers there (the user's decision of 09.11.2026)
ANALYSIS_FILES = ("{stem}_analysis.json", "{stem}_planner.json", "{stem}_report.html",
                  "{stem}_labels_scan_numbering.nii.gz")


class DoctorAgeError(ValueError):
    pass


def record_path(image_path) -> Path:
    """``<ID>_age.json`` next to the volume (also for predict's ``<ID>_image``)."""
    from .ids import strip_volume_name
    from .io import strip_volume_ext

    p = Path(image_path)
    return p.with_name(strip_volume_name(strip_volume_ext(p.name)) + "_age.json")


def read_record(image_path) -> dict | None:
    p = record_path(image_path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
    except (ValueError, UnicodeDecodeError):
        return None                           # a broken record gives no age
    return doc if isinstance(doc, dict) and doc.get("schema_version") == SCHEMA else None


def parse(text, params=None) -> str:
    """The doctor's age as a DICOM AS string: a number with its unit (``15Y``, ``015Y``, ``150M``, ``15 years``,
    ``36 W``); a number without a unit is refused - also under 18, where a header's would read as a minor's (the
    doctor says which) - and so is an age over the plausible maximum (``age_plausible_max_years``)."""
    max_years, adult = volmeta.age_limits(params)
    age, _warnings, state = volmeta.header_age(text, unitless_years=False, max_years=max_years, adult_years=adult)
    if state == "ok":
        return age
    if state in ("unitless", "unitless_minor"):
        raise DoctorAgeError("give the age with its unit: 15Y (years) or 150M (months)")
    if state == "absent":
        raise DoctorAgeError("--age is empty")
    raise DoctorAgeError(f"--age does not read as an age at the study under {max_years:g} years (15Y, 150M)")


def record(study_id: str, volume_sha256: str, age: str, user: str, role: str, event_id: str) -> dict:
    """The record: whose volume (its voxel digest, so that it never carries over to another volume), the age, who
    gave it (a clinician's ID and role) and the event.  No date: the day of a review can be the day of the visit."""
    return {"schema_version": SCHEMA, "study_id": study_id, "volume_sha256": volume_sha256, "age": age,
            "statement": "the patient's age at this study, which its header does not give in a form that reads",
            "by": {"user": user, "role": role}, "event": {"id": event_id}, "derived": []}


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _derived(doc: dict) -> list[dict]:
    """The record's ``derived`` entries that are entries (a malformed one is no entry: recheck N3)."""
    d = doc.get("derived")
    return [x for x in d if isinstance(x, dict) and isinstance(x.get("volume_sha256"), str)] if isinstance(d, list) \
        else []


def with_derived(doc: dict, volume_sha256: str, by: str) -> dict:
    derived = [d for d in _derived(doc) if d.get("volume_sha256") != volume_sha256]
    return {**doc, "derived": derived + [{"volume_sha256": volume_sha256, "by": by}]}


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def holds_for(doc: dict | None, volume_sha256s, study_id: str | None = None) -> bool:
    """Does the record hold for one of these volume digests (and this study): its own volume or one predict derived
    from it, given by a doctor named by ID at an event, with a DICOM AS age?  A record with a field of the wrong type
    holds for nothing (it never crashes the command: recheck N3)."""
    d = _mapping(doc)
    by, event = _mapping(d.get("by")), _mapping(d.get("event"))
    digests = {x for x in (d.get("volume_sha256"), *(e["volume_sha256"] for e in _derived(d))) if _text(x)}
    wanted = {volume_sha256s} if isinstance(volume_sha256s, str) else \
        {x for x in (volume_sha256s or ()) if isinstance(x, str)}
    return d.get("schema_version") == SCHEMA and bool(wanted & digests) and \
        (study_id is None or d.get("study_id") == study_id) and by.get("role") in ROLES and \
        _text(by.get("user")) and _text(event.get("id")) and \
        isinstance(d.get("age"), str) and bool(volmeta.AGE.match(d["age"]))


def age_for(paths, volume_sha256s, study_id: str | None = None, params=None) -> str | None:
    """The doctor's age of a record next to one of ``paths`` that holds for one of these volume digests, or None.
    (An age over the plausible maximum, which ``parse`` refuses, the dentition check blocks as implausible.)"""
    for p in paths:
        if p is None:
            continue
        doc = read_record(p)
        if doc is not None and holds_for(doc, volume_sha256s, study_id):
            return doc["age"]
    return None


def outputs_path(image_path) -> Path:
    """``<ID>_predict_outputs.json`` next to the anonymised volume: the folders predict wrote the study's outputs to."""
    from .ids import strip_volume_name
    from .io import strip_volume_ext

    p = Path(image_path)
    return p.with_name(strip_volume_name(strip_volume_ext(p.name)) + "_predict_outputs.json")


def read_outputs(image_path, study_id: str) -> tuple[list[dict], str]:
    """The folders noted for this study and what the list was: ``ok``, ``absent`` (predict of an earlier version, or a
    list it could not write), ``unreadable`` or ``foreign`` (another study's, or not a list of folders)."""
    p = outputs_path(image_path)
    if not p.is_file():
        return [], "absent"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError, OSError, RecursionError):
        return [], "unreadable"
    folders = doc.get("folders") if isinstance(doc, dict) else None
    if not isinstance(doc, dict) or doc.get("schema_version") != OUTPUTS_SCHEMA or doc.get("study_id") != study_id \
            or not isinstance(folders, list):
        return [], "foreign"
    return [f for f in folders if isinstance(f, dict) and _text(f.get("path"))], "ok"


def note_output_folder(image_path, out_dir, study_id: str, config=None, log=print) -> None:
    """predict notes the folder it wrote to next to the volume it read, with the configuration folder it ran under
    (``--config``; none: the package's), both relative to the volume's folder (absolute only across drives: recheck
    N7), once per folder."""
    from .io import write_json

    vol_dir = Path(image_path).resolve().parent
    rel = _relative(Path(out_dir).resolve(), vol_dir)
    cfg = None if config is None else _relative(Path(config).resolve(), vol_dir)
    noted, state = read_outputs(image_path, study_id)
    if state in ("unreadable", "foreign"):
        log("[predict] the list of predict's folders next to the volume did not read or was not this study's: it is "
            "written anew with this folder - folders noted before are not reached by a later age of the doctor "
            "(predict again there)")
    folders = [f for f in noted if f["path"] != rel] + [{"path": rel, "config": cfg}]
    try:
        write_json(outputs_path(image_path), {"schema_version": OUTPUTS_SCHEMA, "study_id": study_id,
                                               "folders": folders})
    except OSError:
        log("[predict] could not note this output folder next to the volume: a later age of the doctor will not "
            "reach it (predict again after giving the age)")


def _relative(path: Path, base: Path) -> str:
    try:
        return Path(os.path.relpath(path, base)).as_posix()
    except ValueError:                                    # another drive
        return path.as_posix()


def _age_block(dentition) -> bool:
    """predict's verdict blocked the numbering by the age (a minor's, one that did not read, was not verified, was
    implausible, a missing sidecar) or under an unknown age - not where the age was known and the image decided."""
    from .qa import dentition as DQ

    basis = (dentition or {}).get("basis") or [""] if isinstance(dentition, dict) else [""]
    return DQ.blocked(dentition) and str(basis[0]).startswith("age_")


def _inside(path: Path, folder: Path) -> bool:
    """A directory that is the folder's own (not a link out of it)."""
    try:
        return not path.is_symlink() and path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def analysis_files(folder: Path, stem: str) -> list[Path]:
    """The files analyze writes for this study into a folder (run does: predict's folder) - exact names, never another
    study's whose name starts with this one (recheck m6); a linked ``fusion`` folder is not followed (m7)."""
    import re

    out = [folder / name.format(stem=stem) for name in ANALYSIS_FILES]
    fusion = folder / "fusion"
    if fusion.is_dir() and _inside(fusion, folder):
        pattern = re.compile(re.escape(stem) + r"_(\d{2}_(root|tooth_cbct|crown)\.stl|planner_scan_frame\.json|"
                             r"fusion\.json)")
        out += [f for f in sorted(fusion.iterdir()) if pattern.fullmatch(f.name)]
    return [f for f in out if f.is_file() or f.is_symlink()]


def _judges(entry: dict, seg: dict, P_now, config_now, vol_dir: Path):
    """The configurations that judge a folder: the one predict noted for it (relative to the volume's folder), if it
    still is the one its record was made under, and the one in force for this command - the age blocks there if any
    of them blocks it (a block is the safe side; recheck S2).  Returns ``(params list, whether the folder's own
    configuration was among them)``."""
    from .params import ConfigError, load_params
    from .predict import config_digests

    made = ((seg.get("provenance") or {}).get("configs")) or {}
    judges, own = [], False
    if config_digests(P_now, config_now) == made:
        judges, own = [P_now], True
    else:
        judges = [P_now]
        try:
            cfg = entry.get("config")
            cfg = None if cfg is None else (cfg if Path(cfg).is_absolute() else vol_dir / cfg)
            P_f = load_params(cfg)
            if config_digests(P_f, cfg) == made:
                judges, own = [P_f, P_now], True
        except (ConfigError, OSError, ValueError, TypeError):
            pass
    return judges, own


def update_outputs(image_path, doc: dict, volume_sha256: str, study_id: str, file_stem: str, params=None,
                   config=None, log=print, who: str = "confirm-age") -> dict:
    """The doctor's age (``doc``, the record next to the volume) reaches predict's folders of this volume, as an age
    that arrives late reaches analyze: each found folder whose outputs are of these voxels gets the record for its
    image (``derived``); where the age blocks - judged under the folder's own configuration and the one in force (S2)
    - and the folder still holds numbers (its map or predict's record of it: as they are on disk, whatever predict's
    verdict there says - recheck N2, N5), predict's numbers are withdrawn there (its own map only; an edited map keeps
    its numbers and is named, S4; a map without sides has none, m1) and the folder's analysis files of the study go.
    A folder whose label map is not there under predict's name (saved by another program under another name) gets the
    record all the same, and loses the study's analysis files to a minor's age (N4).  A folder that fails - also where
    the folder itself cannot be looked into (N1) - is named by the type of the error only and the rest go on (S1); one
    is counted as reached only when all of it went through.  Returns ``{"list", "updated", "withdrawn", "edited",
    "no_map", "stricter", "missing", "other", "failed", "config"}`` (folder paths as noted; ``list`` what the list
    was)."""
    import numpy as np
    import SimpleITK as sitk

    from . import labels as L
    from . import provenance as PV
    from .io import read_image, read_json, write_json
    from .params import load_params
    from .predict import withdraw_numbers
    from .qa import dentition as DQ

    P = params if params is not None else load_params(config)
    vol_dir = Path(image_path).resolve().parent
    entries, state = read_outputs(image_path, study_id)
    res = {"list": state, "updated": [], "withdrawn": [], "edited": [], "no_map": [], "stricter": [], "missing": [],
           "other": [], "failed": [], "config": []}
    for entry in entries:
        done = []                                       # what happened in the folder, said once it all went through
        try:
            folder = Path(entry["path"])
            folder = folder if folder.is_absolute() else vol_dir / folder
            image = folder / f"{file_stem}_image.nii.gz"
            labels = folder / f"{file_stem}_labels.nii.gz"
            seg_path = folder / f"{file_stem}_segmentation.json"
            # inside the try: a folder closed to this user raises here on some systems (N1)
            if not (image.is_file() and seg_path.is_file()):
                res["missing"].append(entry["path"])
                continue
            seg = read_json(seg_path)
            inputs = ((seg.get("provenance") or {}).get("inputs") or {}) if isinstance(seg, dict) else {}
            if inputs.get("input_sha256") != volume_sha256:
                res["other"].append(entry["path"])      # it holds the outputs of other voxels now: not changed
                continue
            write_json(record_path(image), with_derived(doc, PV.image_digest(read_image(image)), "predict"))
            qa = seg.get("qa") or {}
            old, ori = qa.get("dentition"), qa.get("orientation") or {}
            judges, own = _judges(entry, seg, P, config, vol_dir)
            if not own:
                done.append("config")
            minor = (volmeta.age_years(doc["age"]) or 0) < max(Pj["dentition_adult_age_years"] for Pj in judges)
            if not labels.is_file():
                if minor and seg.get("mask_variant") == "fdi":
                    for f in analysis_files(folder, file_stem):
                        f.unlink()
                elif _age_block(old) and not minor:
                    done.append("stricter")
                done.append("no_map")
            else:
                lbl = sitk.ReadImage(str(labels))
                new = next((d for d in (DQ.assess(lbl, doc["age"], Pj, age_source="doctor", age_status="known")
                                        for Pj in judges) if DQ.blocked(d)), None)
                numbered = seg.get("mask_variant") == "fdi" or \
                    bool(L.numbered_values(np.unique(sitk.GetArrayViewFromImage(lbl))))
                if new is not None and numbered:
                    # the analysis files first, predict's record last (withdraw_numbers): should anything fail on the
                    # way, the folder still holds numbers and the same command again does it all (S1, N2)
                    for f in analysis_files(folder, file_stem):
                        f.unlink()
                    if inputs.get("labels_sha256") == PV.image_digest(lbl):
                        withdraw_numbers(labels, new, ori, log=log, who=who)
                        done.append("withdrawn")
                    else:
                        done.append("edited")           # edited after predict: its numbers stay in the map (S4)
                elif _age_block(old) and not minor:
                    # predict's map there is without numbers by the age: an adult's age may lift it, but numbers come
                    # only from predict again (the map has none to give back; judged on it, it blocks anyway)
                    done.append("stricter")
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as exc:
            res["failed"].append(f"{entry['path']} ({type(exc).__name__})")
            continue
        res["updated"].append(entry["path"])
        for key in done:
            res[key].append(entry["path"])
    return res
