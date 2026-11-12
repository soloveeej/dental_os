"""JSON Schemas of the module's files and a small validation helper."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

SCHEMAS = {
    "findings": "tmj_findings.schema.json",
    "flags": "tmj_flags.schema.json",
    "review": "tmj_review.schema.json",
    "clinical_input": "clinical_input.schema.json",
    "series_inventory": "series_inventory.schema.json",
    "dataset_manifest": "dataset_manifest.schema.json",
    "data_card": "data_card.schema.json",
    "model_card": "model_card.schema.json",
}


@lru_cache(maxsize=None)
def load_schema(name: str) -> dict[str, Any]:
    try:
        filename = SCHEMAS[name]
    except KeyError:
        raise KeyError(f"unknown schema '{name}', expected one of {sorted(SCHEMAS)}") from None
    text = resources.files(__package__).joinpath(filename).read_text(encoding="utf-8")
    schema = json.loads(text)
    Draft202012Validator.check_schema(schema)
    return schema


def validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(load_schema(name), format_checker=FormatChecker())


def validation_errors(name: str, instance: Any) -> list[str]:
    """Human-readable list of schema violations (empty when valid)."""
    errors = sorted(validator(name).iter_errors(instance), key=lambda e: list(e.absolute_path))
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in errors]


def validate(name: str, instance: Any) -> None:
    errs = validation_errors(name, instance)
    if errs:
        raise ValueError(f"{name} does not match its schema:\n  " + "\n  ".join(errs[:20]))
