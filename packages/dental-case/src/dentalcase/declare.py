"""The clinician's declarations of a case: the dentition stage and the age at each study, the sex (brief 4.6;
PLT-RUN-04; decision П-6).

They are data of the case with one source of truth: `declarations.json` in the case folder, written only by
`declare()`. The stage and the age are declared per study, because both change with the years: a scan at 8 and a
scan at 14 of one patient may be a mixed and a permanent dentition (review of phase 1b). The clinician declares, or
the assistant with the clinician's confirmation; the patient never does (`roles.py`). Each declaration keeps
`declared_by` (what the case shows) and `by`, the pseudonymous id of the clinician who declared or confirmed it:
the orchestrator passes it to the module tool that records a clinician's confirmation (dental-ct `confirm-age
--by`), and it never enters the case document. After a declaration the manifest and the case are made again.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from . import manifest, roles, vocab

SCHEMA = "dental-case/declarations/0.2"
FILE = "declarations.json"
KEYS = {"schema", "dentition_stage", "age_at_study", "sex"}
UNITS = ("years", "months")


class DeclarationError(ValueError):
    pass


def empty() -> dict:
    return {"schema": SCHEMA, "dentition_stage": {}, "age_at_study": {}, "sex": None}


def load(case_dir) -> dict:
    """The declarations of the case (none declared yet: empty)."""
    path = Path(case_dir) / FILE
    if not path.is_file():
        return empty()
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise DeclarationError("declarations.json does not read as JSON") from None
    problems = _problems(doc)
    if problems:
        raise DeclarationError("declarations.json: " + "; ".join(problems))
    return doc


def _item_ok(item, value_ok, extra=()) -> bool:
    return (isinstance(item, dict) and set(item) == {"value", "declared_by", "by", *extra}
            and value_ok(item["value"]) and item["declared_by"] in vocab.DECLARED_BY and roles.valid_id(item["by"]))


def _age_ok(item) -> bool:
    return _item_ok(item, lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 1500, ("unit",)) \
        and item["unit"] in UNITS


def _stage_ok(item) -> bool:
    return _item_ok(item, lambda v: v in vocab.DENTITION_STAGES)


def _problems(doc) -> list[str]:
    if not isinstance(doc, dict) or set(doc) != KEYS or doc.get("schema") != SCHEMA:
        return [f"expected the keys {sorted(KEYS)} and schema {SCHEMA}"]
    out = []
    if doc["sex"] is not None and not _item_ok(doc["sex"], vocab.SEXES.__contains__):
        out.append("sex")
    for name, ok in (("dentition_stage", _stage_ok), ("age_at_study", _age_ok)):
        if not isinstance(doc[name], dict):
            out.append(name)
        else:
            out += [f"{name}.{k}" for k, v in doc[name].items() if not ok(v)]
    return out


def declare(case_dir, actor: roles.Actor, *, confirmed_by: roles.Actor | None = None,
            dentition_stage: dict | None = None, age_at_study: dict | None = None, sex=None) -> dict:
    """Record what `actor` declares; an assistant needs the clinician's confirmation (`confirmed_by`), and the
    patient, the admin and the auditor may not. `dentition_stage`: {study key: "permanent" | "mixed" | "primary"};
    `age_at_study`: {study key: (value, "years" | "months")}, for studies with a modality the intake made. A value
    declared again replaces the earlier one. Returns the declarations; the manifest and the case are made again."""
    declared_by = roles.declared_by(actor, confirmed_by)
    by = roles.clinician_id(actor, confirmed_by)
    case_dir = Path(case_dir)
    try:
        studies = manifest.study_modalities(case_dir)
    except FileNotFoundError:
        raise DeclarationError("no intake report in the case folder: the intake comes first") from None
    if not dentition_stage and not age_at_study and sex is None:
        raise DeclarationError("nothing to declare")
    doc = load(case_dir)
    for key in list(dentition_stage or {}) + list(age_at_study or {}):
        if studies.get(key, ("attachment",))[0] == "attachment":
            raise DeclarationError(f"no study {key!r} with a modality in the intake report: declare after the intake")
    for key, stage in (dentition_stage or {}).items():
        if stage not in vocab.DENTITION_STAGES:
            raise DeclarationError(f"a dentition stage is one of {vocab.DENTITION_STAGES}")
        doc["dentition_stage"][key] = {"value": stage, "declared_by": declared_by, "by": by}
    for key, given in (age_at_study or {}).items():
        value, unit = given
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 1500 or unit not in UNITS:
            raise DeclarationError("an age is a whole number of years or months (0…1500)")
        doc["age_at_study"][key] = {"value": value, "unit": unit, "declared_by": declared_by, "by": by}
    if sex is not None:
        if sex not in vocab.SEXES:
            raise DeclarationError(f"sex is one of {vocab.SEXES}")
        doc["sex"] = {"value": sex, "declared_by": declared_by, "by": by}
    for name in ("dentition_stage", "age_at_study"):
        doc[name] = dict(sorted(doc[name].items()))
    _write(case_dir / FILE, doc)
    manifest.refresh(case_dir)
    return doc


def _write(path: Path, doc: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def clinical_input(doc: dict) -> dict:
    """The declarations as the case document holds them: without `by`."""
    sex = doc["sex"]
    return {"dentition_stage": {k: {"value": s["value"], "declared_by": s["declared_by"]}
                                for k, s in sorted(doc["dentition_stage"].items())},
            "age_at_study": {k: {"value": a["value"], "unit": a["unit"], "declared_by": a["declared_by"]}
                             for k, a in sorted(doc["age_at_study"].items())},
            "sex": None if sex is None else sex["value"]}


def age_argument(age: dict) -> str:
    """An age at a study in the form dental-ct takes it: 29Y, 150M."""
    return f"{age['value']}{'Y' if age['unit'] == 'years' else 'M'}"
