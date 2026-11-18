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
                  "{stem}_labels_scan_numbering.nii.gz", "{stem}_renumbering.json")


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


def _analysis_numbered(folder: Path, stem: str) -> bool:
    """May the study's analysis files in the folder hold tooth numbers?  Any of them there, unless they are only a
    blocked analysis's: its record says it was blocked (rule 3.6 or the orientation) and no renumbered map or fusion
    file of the study lies beside it - a blocked analyze removes those (recheck N9; review S1)."""
    from .analysis.pipeline import is_blocked

    files = analysis_files(folder, stem)
    if not files:
        return False
    a = folder / f"{stem}_analysis.json"
    plain = {a, folder / f"{stem}_planner.json", folder / f"{stem}_report.html"}
    if any(f not in plain for f in files):
        return True
    try:
        doc = json.loads(a.read_text(encoding="utf-8")) if a.is_file() and not a.is_symlink() else None
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        doc = None
    return not (isinstance(doc, dict) and is_blocked(doc))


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


def update_outputs(image_path, doc: dict | None, volume_sha256: str | None, study_id: str, file_stem: str,
                   params=None, config=None, log=print, who: str = "confirm-age", *, age_status: str = "known",
                   age: str | None = None, age_source: str | None = None, folders=(),
                   dry_run: bool = False) -> dict:
    """A new age reaches predict's folders of this volume, as an age that arrives late reaches analyze - the
    doctor's (``doc``, the record next to the volume) or, with ``doc`` None, the patient block ``migrate`` writes
    (``age_status`` with ``age`` and ``age_source`` - the user's decision of 11.11.2026), taken in each folder as
    analyze takes it there: where its status blocks, the doctor's age for the voxels predict read lifts it (review
    S2) - of the record next to the volume and the folder's copy, the stricter (recheck N2).  The folders: the ones noted next to the volume (``image_path``) and ``folders`` (absolute paths: predict's
    folders migrate finds among the folders it is given).  Each found folder whose outputs are of these voxels (any,
    with ``volume_sha256`` None: migrate's age is the study's) gets the doctor's record for its image (``derived``);
    where the age blocks - judged under the folder's own configuration and the one in force (S2, S4) - and numbers
    remain there (predict's own files, as they are on disk whatever predict's verdict says - recheck N2, N5 - or the
    study's analysis files: review S1), predict's numbers are withdrawn (a map edited after predict is the doctor's
    work and keeps its numbers while predict's own files lose theirs, 11.11.2026; a map without sides has none, m1)
    and the study's numbered analysis files there go.  A folder whose label map is not there under predict's name
    gets the record all the same; an age that blocks takes the numbers out of predict's record, colour table and
    meshes there, and the study's numbered analysis files go (N4, review m5).  A folder that fails - also where the
    folder itself cannot be looked into (N1) - is named by the type of the error only and the rest go on (S1); one
    is counted as reached only when all of it went through.  ``dry_run``: nothing is written or removed, the folders
    are counted as they would be.  Returns ``{"list", "updated", "withdrawn", "edited", "removed", "no_map",
    "stricter", "missing", "other", "failed", "config"}`` (folder paths as noted; ``list`` what the list was;
    ``removed``: the folders where anything numbered was taken away; ``edited``: the folders of an edited numbered
    map where the age blocks, named whether or not anything else went - recheck N4)."""
    import numpy as np
    import SimpleITK as sitk

    from . import labels as L
    from . import provenance as PV
    from .io import read_image, read_json, write_json
    from .params import load_params
    from .predict import withdraw_numbers
    from .qa import dentition as DQ

    P = params if params is not None else load_params(config)
    res = {"list": "absent", "updated": [], "withdrawn": [], "edited": [], "removed": [], "no_map": [], "stricter": [],
           "missing": [], "other": [], "failed": [], "config": []}
    entries, vol_dir = [], Path.cwd()
    if image_path is not None:
        vol_dir = Path(image_path).resolve().parent
        entries, res["list"] = read_outputs(image_path, study_id)
    seen = set()
    for f in folders:
        entries.append({"path": Path(f).resolve().as_posix(), "config": None})
    age = doc["age"] if doc is not None else age
    for entry in entries:
        done = []                                       # what happened in the folder, said once it all went through
        try:
            folder = Path(entry["path"])
            folder = folder if folder.is_absolute() else vol_dir / folder
            if folder.resolve() in seen:
                continue                                # noted next to the volume and found among the folders too
            seen.add(folder.resolve())
            image = folder / f"{file_stem}_image.nii.gz"
            labels = folder / f"{file_stem}_labels.nii.gz"
            seg_path = folder / f"{file_stem}_segmentation.json"
            # inside the try: a folder closed to this user raises here on some systems (N1)
            if not (image.is_file() and seg_path.is_file()):
                res["missing"].append(entry["path"])
                continue
            seg = read_json(seg_path)
            inputs = ((seg.get("provenance") or {}).get("inputs") or {}) if isinstance(seg, dict) else {}
            if volume_sha256 is not None and inputs.get("input_sha256") != volume_sha256:
                res["other"].append(entry["path"])      # it holds the outputs of other voxels now: not changed
                continue
            if doc is not None and not dry_run:
                write_json(record_path(image), with_derived(doc, PV.image_digest(read_image(image)), "predict"))
            qa = seg.get("qa") or {}
            old, ori = qa.get("dentition"), qa.get("orientation") or {}
            judges, own = _judges(entry, seg, P, config, vol_dir)
            if not own:
                done.append("config")
            adult = max(Pj["dentition_adult_age_years"] for Pj in judges)
            plausible = min(Pj["age_plausible_max_years"] for Pj in judges)
            if doc is not None:
                f_age, f_source, f_status = age, "doctor", "known"
                blocks = (volmeta.age_years(age) or 0) < adult
            else:
                # migrate: the age as analyze takes it in this folder - where the sidecar's status blocks, the
                # doctor's age (its record here or next to the volume, for the voxels predict read) lifts it
                # (08.11.2026; review S2) - judged under the folder's configuration and the command's (S4)
                f_age, f_source, f_status = age, age_source, age_status
                if f_age is None:
                    want = {x for x in (inputs.get("input_sha256"), volume_sha256) if isinstance(x, str)}
                    # the record next to the volume is the doctor's current statement, the folder's is a copy:
                    # where both hold and differ, the younger age - the stricter - decides (recheck N2)
                    ages = [a for a in ((age_for([Path(image_path)], want, study_id, P) if image_path is not None
                                         else None), age_for([image], want, study_id, P)) if a]
                    if ages:
                        doctor = min(ages, key=lambda a: volmeta.age_years(a) or 0)
                        f_age, f_source, f_status = doctor, "doctor", "known"
                years = volmeta.age_years(f_age)
                blocks = f_status in volmeta.BLOCKING_AGE_STATUSES or (f_age is not None and years is None) or \
                    (years is not None and (years < adult or years > plausible))
            # migrate looks further only where the age blocks; the doctor's age goes on to say "stricter" too
            proceed = doc is not None or blocks
            if not labels.is_file():
                if proceed and blocks:
                    # no map under predict's name (another program's, say): predict's own record, colour table and
                    # meshes lose their numbers, and the study's numbered analysis files go (N4, review m5)
                    record_numbered = seg.get("mask_variant") == "fdi"
                    analysis_numbered = _analysis_numbered(folder, file_stem)
                    if (record_numbered or analysis_numbered) and not dry_run:
                        if analysis_numbered:
                            for f in analysis_files(folder, file_stem):
                                f.unlink()
                        if record_numbered:
                            withdraw_numbers(labels, None, ori, log=log, who=who, keep_map=True)
                    if record_numbered or analysis_numbered:
                        done += ["withdrawn", "removed"]
                elif doc is not None and _age_block(old) and not blocks:
                    done.append("stricter")
                done.append("no_map")
            elif proceed:
                lbl = sitk.ReadImage(str(labels))
                # numbers as they are on disk (N2, N5): predict's own files hold them where its record says so or
                # its own map has them; a map edited after predict is the doctor's (11.11.2026), and the study's
                # analysis files may hold the numbers of either (review S1)
                own_map = inputs.get("labels_sha256") == PV.image_digest(lbl)
                map_numbered = bool(L.numbered_values(np.unique(sitk.GetArrayViewFromImage(lbl))))
                predict_numbered = seg.get("mask_variant") == "fdi" or (own_map and map_numbered)
                analysis_numbered = _analysis_numbered(folder, file_stem)
                edited = map_numbered and not own_map           # the doctor's numbered map: named (answer 7)
                # the dentition check only where there are numbers to take away or to name
                new = next((d for d in (DQ.assess(lbl, f_age, Pj, age_source=f_source, age_status=f_status)
                                        for Pj in judges) if DQ.blocked(d)), None) \
                    if (predict_numbered or analysis_numbered or edited) else None
                if new is not None:
                    # the analysis files first, predict's record last (withdraw_numbers): should anything fail on the
                    # way, the folder still holds numbers and the same command again does it all (S1, N2)
                    if not dry_run:
                        if analysis_numbered:
                            for f in analysis_files(folder, file_stem):
                                f.unlink()
                        if predict_numbered:
                            # an edited map (S4) is the doctor's work and keeps its numbers; predict's own files
                            # lose theirs (the user's decision of 11.11.2026)
                            withdraw_numbers(labels, new, ori, log=log, who=who, keep_map=not own_map)
                    if predict_numbered or analysis_numbered:
                        done.append("removed")
                    # an edited numbered map is named whenever the age blocks there - nothing of it is rewritten, so
                    # the same age again names it again (recheck N4)
                    done.append("edited" if edited else "withdrawn")
                elif doc is not None and _age_block(old) and not blocks:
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


SOURCE_SCHEMA = "ct_predict_source.v1"


def source_path(image_path) -> Path:
    """``<ID>_predict_source.json`` in predict's folder: the volume predict read, relative to the folder, and its
    voxels' sha256 (the user's decision of 11.11.2026)."""
    from .ids import strip_volume_name
    from .io import strip_volume_ext

    p = Path(image_path)
    return p.with_name(strip_volume_name(strip_volume_ext(p.name)) + "_predict_source.json")


def note_source(image_path, volume_path, volume_sha256: str, study_id: str) -> None:
    """Note in predict's folder the volume it read: its path relative to the folder - none where they lie on two
    drives (no absolute path, with its folder names, goes into the folder: review m10) - and its voxels' sha256."""
    from .io import write_json

    folder = Path(image_path).resolve().parent
    try:
        rel = Path(os.path.relpath(Path(volume_path).resolve(), folder)).as_posix()
    except ValueError:                                    # another drive
        rel = None
    write_json(source_path(image_path), {"schema_version": SOURCE_SCHEMA, "study_id": study_id, "volume": rel,
                                         "volume_sha256": volume_sha256})


_UNREADABLE = "<does not read>"


def _plain(path: Path):
    """A JSON file as it compares: None when it is not there, without ``derived`` (each copy of the doctor's record
    names its own image), a marker when it does not read."""
    try:
        if not path.is_file():
            return None
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError):
        return _UNREADABLE
    return {k: v for k, v in doc.items() if k != "derived"} if isinstance(doc, dict) else doc


# what predict, analyze and meshes take from the anonymiser's sidecar for their decisions, and so what the refusal
# compares of the volume's sidecar and its copy in predict's folder - these and nothing else (the user's decision of
# 12.11.2026; a test holds this list against the fields and keys they read): the study (whose sidecar it is), the age
# of the patient block (rule 3.6, the doctor's age, the source a device profile's reading is judged by) and the device
# strings (the profile that trusts left-right of the header, the record of the device rule, the flag for PatientAge
# without a birth date).  Field -> the keys read (None: the whole value).
DECISION_FIELDS = {"study_id": None, "patient": ("age", "age_source", "age_status"),
                   "device": ("manufacturer", "model", "software_versions")}
# what none of the three reads: the version mark, the days, the acquisition, the geometry, the de-identification text
# - a later version or migrate rewrites them without changing a decision, and a refusal for them would be noise (review
# m1) - and the patient's sex (review 12.11 m2); the same test holds both lists against the sidecar the anonymiser
# writes
OTHER_FIELDS = ("schema_version", "written_by", "days_from_anchor", "acquisition", "geometry", "deidentification")
OTHER_KEYS = {"patient": ("sex",), "device": ()}


def _norm_text(value) -> str:
    """A device string as the decisions read it: spaces at the ends and case aside (match_profile)."""
    return str(value or "").strip().lower()


def _decision_part(doc):
    """What the refusal compares of a sidecar: the fields and keys that enter a decision of predict, analyze or meshes
    - the device strings as the decisions read them (review 12.11 m3)."""
    if not isinstance(doc, dict):
        return doc
    out = {}
    for field, keys in DECISION_FIELDS.items():
        value = doc.get(field)
        if keys is not None:
            block = _mapping(value)
            value = {k: (_norm_text(block.get(k)) if field == "device" else block.get(k)) for k in keys}
        out[field] = value
    return out


def source_state(image_path, study_id: str) -> tuple[str, str]:
    """Does predict's folder of this image still agree with the volume predict read (the user's decisions of
    11.11.2026 and 12.11.2026)?  ``("none", "")`` - no record of the volume (not predict's folder, or predict before
    0.2.0.dev10); ``("checked", "")``; ``("differs", why)`` - the volume is where the folder notes it, with the
    voxels predict read, and what its sidecar gives for the decisions (``DECISION_FIELDS``: the study, the age, the
    device strings) or the doctor's record next to it differ from the copies here (the advice by which of them:
    review m1);
    ``("unchecked", why)`` - the volume is not there, no path is noted (two drives), or the record does not read.
    The texts name no path."""
    from . import provenance as PV
    from .io import read_image

    rec = _plain(source_path(image_path))
    if rec is None:
        return "none", ""
    if isinstance(rec, dict) and rec.get("schema_version") == SOURCE_SCHEMA and rec.get("study_id") == study_id and \
            rec.get("volume") is None and _text(rec.get("volume_sha256")):
        return "unchecked", "predict's folder and the volume it read lie on two drives (no path noted)"
    if not isinstance(rec, dict) or rec.get("schema_version") != SOURCE_SCHEMA or rec.get("study_id") != study_id or \
            not _text(rec.get("volume")) or not _text(rec.get("volume_sha256")):
        return "unchecked", "the record of the volume predict read in this folder does not read as this study's"
    folder = Path(image_path).resolve().parent
    vol = Path(rec["volume"])
    vol = vol if vol.is_absolute() else folder / vol
    try:
        found = vol.is_file() and PV.image_digest(read_image(vol)) == rec["volume_sha256"]
    except (OSError, RuntimeError, ValueError):
        found = False
    if not found:
        return "unchecked", ("the volume predict read is not where this folder notes it (moved, or other voxels "
                             "there)")
    there, here = _decision_part(_plain(volmeta.sidecar_path(vol))), \
        _decision_part(_plain(volmeta.sidecar_path(image_path)))
    if there != here:
        if isinstance(there, dict) and isinstance(here, dict):
            what = [w for k, w in (("study_id", "another study"), ("patient", "another age"),
                                   ("device", "other device strings")) if there[k] != here[k]]
            gives = f"gives {' and '.join(dict.fromkeys(what))} than its copy in this folder"
        else:
            gives = "and its copy in this folder differ (one of them is not there or does not read)"
        return "differs", (f"the anonymiser's sidecar next to the volume predict read {gives} (the sidecar rewritten "
                           "after predict - by migrate, or by a new anonymisation of a new export after a software "
                           "update, say): what predict decided here by it may no longer hold - run predict here again")
    if _plain(record_path(vol)) != _plain(record_path(image_path)):
        return "differs", ("the doctor's age next to the volume predict read differs from its copy in this folder "
                           "(given after predict, and it did not reach this folder): give the same age again - "
                           "confirm-age on the volume reaches the folders predict noted - or run predict here again")
    return "checked", ""
