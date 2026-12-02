"""The import of a face scan: its geometry as the package's own surface file, and what the package says of it.

- One file, one declared state (`rest`, `smile`, `retractor`): there is no default (PLT-FACE-02 of the platform).
- The scale is `unverified` unless a clinician declares the scanner's passport calibration and the unit of the file
  it exports (`declared_calibration`, with who declares it): the file's unit is never assumed (PLT-FACE-01). The
  declaration is the clinician's alone (`DECLARERS`), and its unit millimetres alone in v1 (`DECLARED_UNITS`). The
  teeth as a reference are the registration's part (register.py); what a declaration is worth beside them is the
  platform's decision.
- The day the scan was taken is never read from the file (a mesh holds none): the registered import
  (`deid.import_face`) takes it from the person and writes only its whole days from the patient's anchor.
- Quality: counted facts, each with advice when it is there; what the package has no method for is listed as not
  assessed (decision Д-93).
- Nothing of the input but vertices and triangles reaches the outputs (meshio.py): the document names the input by
  its sha256 and type only - no file name, no path, no text of the file.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from . import INTENDED_USE, __version__, mesh, meshio
from . import params as P

STATES = ("rest", "smile", "retractor")
SOURCES = ("face_scanner", "phone", "other")
SURFACE_FILE = "face.ply"
DOCUMENT_FILE = "face_scan.json"
PSEUDONYM = re.compile(r"(?=[0-9]{0,7}[A-Z])[A-Z0-9]{8}")
STUDY_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}")
ACTOR = re.compile(r"([a-z][a-z_]{0,31}):([a-z][a-z0-9_-]{0,31})")
# Who may declare a scanner's calibration: a closed list, so that the "role" of a declaration is never a free word
# (it travels into the case document) - and the clinician alone, who answers for the device's passport.
DECLARERS = ("clinician",)
DECLARED_UNITS = ("mm",)
DAYS_SPAN = 36600           # a day from the anchor further than a century is no day (the platform's own bound)
# What an id never holds (the repository's privacy rule: no dates, no card numbers): more than one run of digits,
# or a run of more than three - so no date however it is written (a year and a month, a two-digit year) and no card
# number fits. The platform's own study keys are a name and a number; it screens the keys it is given the same way.
_DIGIT_RUNS = re.compile(r"[0-9]+")


def identifier_like(text: str) -> bool:
    """Whether an id could spell a date or a card number: two runs of digits, or a run of four or more."""
    runs = _DIGIT_RUNS.findall(text)
    return len(runs) > 1 or any(len(r) > 3 for r in runs)
NOT_ASSESSED = (("hair_or_beard", "no_method"), ("glasses", "no_method"), ("eyes_closed", "no_method"),
                ("motion", "no_method"), ("texture_seams", "texture_not_read"))
ADVICE = {
    "holes_present": ("На поверхні є діри ({n}): перезніміть ділянки, яких бракує.",
                      "The surface has holes ({n}): rescan the areas that are missing."),
    "separate_parts": ("Поверхня складається з окремих частин ({n}): приберіть сторонні фрагменти в програмі "
                       "сканера або перезніміть.",
                       "The surface is in separate parts ({n}): remove stray fragments in the scanner's software "
                       "or rescan."),
    "edges_of_more_than_two_triangles": ("Є ребра, спільні для понад двох трикутників ({n}): експортуйте скан знову "
                                         "або перезніміть.",
                                         "Some edges belong to more than two triangles ({n}): export the scan again "
                                         "or rescan."),
    "triangles_without_area": ("Є трикутники без площі ({n}): експортуйте скан знову.",
                               "Some triangles have no area ({n}): export the scan again."),
    "open_boundaries": ("Межа поверхні місцями не замикається ({n}): експортуйте скан знову або перезніміть.",
                        "The surface's boundary does not close in places ({n}): export the scan again or rescan."),
}
NOTICES = {
    "research": ("Лише для досліджень — не для клінічних рішень.",
                 "Research use only — not for clinical decision-making."),
    "geometry_only": ("Прочитано лише геометрію: текстури, кольори, назви й коментарі файла не збережено.",
                      "Geometry only was read: the file's textures, colours, names and comments are not kept."),
    "not_assessed": ("Модуль не перевіряє волосся й бороду, окуляри, заплющені очі та рух під час сканування "
                     "(методу немає), а також шви текстури (текстура не читається) — перегляньте скан самі.",
                     "The module does not check hair and beard, glasses, closed eyes or motion during the scan (it "
                     "has no method), nor texture seams (the texture is not read) — look at the scan yourself."),
    "scale_unverified": ("Масштаб не перевірено: файл не називає одиниць, а міліметри підтверджує лише незалежний "
                         "еталон. Без нього — лише показ, без вимірів.",
                         "The scale is not verified: the file names no unit, and only an independent reference "
                         "confirms millimetres. Without one: display only, no measurements."),
    "scale_declared": ("Масштаб: лікар заявив паспортне калібрування сканера й одиницю файла — міліметри. Модуль "
                       "цього не перевіряє: чи узгоджується заява із зубами, вирішує платформа.",
                       "Scale: a clinician declared the scanner's passport calibration and the file's unit - "
                       "millimetres. The module does not check it: whether the declaration agrees with the teeth "
                       "is the platform's decision."),
}


class ImportRefused(ValueError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


@lru_cache(maxsize=None)
def validator(name: str) -> Draft202012Validator:
    schema = json.loads((Path(__file__).with_name("schemas") / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def check(name: str, doc: dict) -> dict:
    """`doc` when it holds to the package's schema `name`; the package writes nothing else."""
    errors = sorted(validator(name).iter_errors(doc), key=lambda e: list(map(str, e.absolute_path)))
    if errors:
        where = "/".join(map(str, errors[0].absolute_path)) or "root"
        raise AssertionError(f"dental-face made a document its schema {name} refuses at {where}")
    return doc


def actor(text: str | None) -> dict | None:
    """`role:id` as a record: the role one of `DECLARERS`, the id a pseudonymous one (no date, no card number),
    never a name."""
    if text is None:
        return None
    m = ACTOR.fullmatch(text)
    if m is None or identifier_like(m.group(2)):
        raise ImportRefused("declared_by", "role:id, the id a pseudonymous one")
    if m.group(1) not in DECLARERS:
        raise ImportRefused("declared_by_role", "only " + ", ".join(DECLARERS))
    return {"role": m.group(1), "id": m.group(2)}


def declaration(declared_by: str | None, unit: str | None) -> tuple[dict | None, str | None]:
    """(who declares the calibration, the unit declared): both or neither - a calibration without the unit of the
    exported file says nothing of the file, and a unit nobody answers for is an assumption."""
    who = actor(declared_by)
    if (who is None) != (unit is None):
        raise ImportRefused("declaration_incomplete", "who declares the calibration and the unit of the file, both")
    if unit is not None and unit not in DECLARED_UNITS:
        raise ImportRefused("declared_unit", "one of " + ", ".join(DECLARED_UNITS))
    return who, unit


def quality(facts: dict) -> dict:
    counted = {"holes_present": facts["holes"], "separate_parts": facts["parts"] if facts["parts"] > 1 else 0,
               "edges_of_more_than_two_triangles": facts["edges_of_more_than_two_triangles"],
               "triangles_without_area": facts["triangles_without_area"], "open_boundaries": facts["open_boundaries"]}
    flags = [k for k, n in counted.items() if n]
    return {"facts": {k: facts[k] for k in ("holes", "largest_hole_length", "parts", "open_boundaries",
                                            "edges_of_more_than_two_triangles", "triangles_without_area",
                                            "vertices_in_no_triangle")},
            "flags": flags,
            "advice": [{"code": k, "uk": ADVICE[k][0].format(n=counted[k]), "en": ADVICE[k][1].format(n=counted[k])}
                       for k in flags],
            "not_assessed": [{"check": c, "reason": r} for c, r in NOT_ASSESSED]}


def import_scan(raw: bytes, *, state: str, source: str, case_id: str, study_id: str, synthetic: bool = False,
                calibration_declared_by: str | None = None, declared_unit: str | None = None,
                days_from_anchor: int | None = None, params=None) -> tuple[dict, bytes]:
    """(`face_scan.v1` document, the bytes of `face.ply`) of a scan file's bytes. `days_from_anchor`: the scan's
    day as the registered import counted it (deid.py); nothing here reads a date."""
    params = params or P.load()
    if state not in STATES:
        raise ImportRefused("state", "one of " + ", ".join(STATES))
    if source not in SOURCES:
        raise ImportRefused("source", "one of " + ", ".join(SOURCES))
    if not isinstance(case_id, str) or PSEUDONYM.fullmatch(case_id) is None:
        raise ImportRefused("case_id", "a pseudonym: 8 capitals or digits, at least one a letter")
    if not isinstance(study_id, str) or STUDY_ID.fullmatch(study_id) is None or identifier_like(study_id):
        raise ImportRefused("study_id", "lowercase letters, digits, '-' and '_'; one number of at most three "
                                        "digits")
    if days_from_anchor is not None and (not isinstance(days_from_anchor, int) or isinstance(days_from_anchor, bool)
                                         or abs(days_from_anchor) > DAYS_SPAN):
        raise ImportRefused("days_from_anchor", "whole days")
    declared, unit = declaration(calibration_declared_by, declared_unit)
    try:
        V, F, kind = meshio.read(raw, int(params.max_vertices), int(params.max_triangles))
    except meshio.MeshError as e:
        raise ImportRefused(e.code, e.detail) from None
    ply = meshio.write_own(V, F)
    facts = mesh.facts(V, F)
    notices = ["research", "geometry_only", "scale_declared" if declared else "scale_unverified", "not_assessed"]
    doc = {
        "format": "face_scan.v1",
        "module": {"name": "dental-face", "version": __version__},
        "research_use_only": True,
        "intended_use": INTENDED_USE,
        "case_id": case_id,
        "study_id": study_id,
        "days_from_anchor": days_from_anchor,
        "synthetic": bool(synthetic),
        "state": state,
        "source": {"class": source},
        "input": {"type": kind, "sha256": hashlib.sha256(raw).hexdigest()},
        "surface": {"file": SURFACE_FILE, "sha256": hashlib.sha256(ply).hexdigest(), "vertices": facts["vertices"],
                    "triangles": facts["triangles"], "extent": facts["extent"], "mean_edge": facts["mean_edge"],
                    "units": "as_exported"},
        "scale": {"status": "declared_calibration" if declared else "unverified", "declared_by": declared,
                  "unit": unit, "factor_to_mm": 1.0 if declared else None},
        "quality": quality(facts),
        "notices": {"uk": [NOTICES[k][0] for k in notices], "en": [NOTICES[k][1] for k in notices]},
        "params_sha256": params.sha256,
    }
    return check("face_scan.v1.schema.json", doc), ply


def load(folder) -> tuple[dict, bytes]:
    """(document, surface bytes) of a folder `import` wrote; refused unless the surface is the one the document
    names and the package's own file."""
    folder = Path(folder)
    try:
        doc = json.loads((folder / DOCUMENT_FILE).read_text(encoding="utf-8"))
        ply = (folder / SURFACE_FILE).read_bytes()
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ImportRefused("not_an_import_folder") from None
    if not isinstance(doc, dict) or list(validator("face_scan.v1.schema.json").iter_errors(doc)):
        raise ImportRefused("not_an_import_folder", "face_scan.json")
    if hashlib.sha256(ply).hexdigest() != doc["surface"]["sha256"] or meshio.own_counts(ply) is None:
        raise ImportRefused("surface_is_not_the_documents")
    return doc, ply


def write(folder, doc: dict, ply: bytes) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / SURFACE_FILE).write_bytes(ply)
    (folder / DOCUMENT_FILE).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
