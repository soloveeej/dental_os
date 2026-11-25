"""Request bodies are validated against the components of api/openapi.yaml (OpenAPI 3.1 = JSON Schema 2020-12),
with the result schema registered under the URIs its `$ref`s resolve to. The contract file is the single
source of truth for what a client may send (e.g. `patient` holds only age and sex: no names, contacts or dates).
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from ..contracts import schema_path

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$"
# a case is the clinic's pseudonym of the patient (ids.csv anon_id: 8 capitals and digits, at least one letter, as
# every module's de-identifier makes it): an id that could carry a name, a card number or a date is refused at the door,
# so that neither the store nor the access log ever holds one (audit P2-16)
CASE_ID_PATTERN = r"^(?=[A-Z0-9]*[A-Z])[A-Z0-9]{8}$"
TIMEPOINT_PATTERN = r"^(initial|final|retention|progress-[0-9]{1,3})$"
LANDMARK_PATTERN = r"^[a-z][a-z0-9_]{0,63}$"


def api_path() -> Path:
    env = os.environ.get("PHOTOANALYSIS_API")
    if env:
        return Path(env) / "openapi.yaml"
    return schema_path().parent.parent / "api" / "openapi.yaml"


@lru_cache(maxsize=1)
def _registry() -> tuple[Registry, str]:
    api = api_path().resolve()
    doc = yaml.safe_load(api.read_text(encoding="utf-8"))
    result = json.loads(schema_path().read_text(encoding="utf-8"))
    api_uri = api.as_uri()
    result_uri = (api.parent / "../schemas/photo-analysis-result.schema.json").resolve().as_uri()
    res_api = Resource(contents=doc, specification=DRAFT202012)
    res_result = Resource(contents=result, specification=DRAFT202012)
    registry = Registry().with_resources([(api_uri, res_api), (result_uri, res_result), (result["$id"], res_result)])
    return registry, api_uri


def validate_component(name: str, body: Any) -> list[str]:
    registry, api_uri = _registry()
    v = Draft202012Validator({"$ref": f"{api_uri}#/components/schemas/{name}"}, registry=registry,
                             format_checker=FormatChecker())
    return [f"{'/'.join(map(str, e.absolute_path)) or '<body>'}: {e.message}" for e in v.iter_errors(body)]
