"""The closed vocabularies of `vocab.py` are exactly the enums of the case schema (PLT-CASE-02)."""
from __future__ import annotations

import json
from importlib import resources

from dentalcase import vocab

SCHEMA = json.loads(resources.files("dentalcase").joinpath("schemas/case.schema.json").read_text(encoding="utf-8"))
D = SCHEMA["$defs"]


def _enum(node) -> list:
    if "enum" in node:
        return node["enum"]
    for alt in node.get("oneOf", []):
        if "enum" in alt:
            return alt["enum"]
    raise AssertionError(f"no enum in {node}")


def test_vocabularies_equal_the_schema_enums():
    assert SCHEMA["properties"]["null_reasons"]["additionalProperties"] == {"$ref": "#/$defs/null_reason"}
    assert _enum(D["null_reason"]["properties"]["reason"]) == list(vocab.NULL_REASONS)
    assert _enum(D["modality"]) == list(vocab.MODALITIES) + ["attachment"]
    assert _enum(D["study"]["properties"]["attachment_kind"]) == list(vocab.ATTACHMENT_KINDS)
    assert _enum(D["study"]["properties"]["mandible_state"]) == list(vocab.MANDIBLE_STATES)
    assert _enum(D["study"]["properties"]["face_scan_state"]) == list(vocab.FACE_SCAN_STATES)
    mr = D["module_result"]["properties"]
    assert _enum(mr["review"]) == list(vocab.REVIEW_DISPLAY)
    assert _enum(mr["kind"]) == list(vocab.RESULT_KINDS)
    assert _enum(mr["mode"]) == list(vocab.MODES)
    assert _enum(mr["rejection"]["oneOf"][1]["properties"]["code"]) == list(vocab.REJECTION_CODES)
    assert _enum(D["validation"]["properties"]["state"]) == list(vocab.VALIDATION_STATES)
    ci = D["clinical_input"]["properties"]
    assert _enum(ci["sex"]) == list(vocab.SEXES)
    assert _enum(D["contradiction"]["properties"]["topic"]) == list(vocab.CONTRADICTION_TOPICS)
    assert _enum(D["contradiction"]["properties"]["withholds"]) == list(vocab.WITHHOLDS)
    assert _enum(D["provenance"]["properties"]["profile"]) == list(vocab.PROFILES)
    available, not_assessed = D["output"]["oneOf"]
    assert _enum(available["properties"]["notices"]["items"]) == list(vocab.NOTICES)
    assert set(_enum(not_assessed["properties"]["reason"])) <= set(vocab.NULL_REASONS)
    assert set(vocab.MODALITY_OF_KIND) == set(vocab.RESULT_KINDS)
    assert set(vocab.MODALITY_OF_KIND.values()) <= set(vocab.MODALITIES)


def test_the_phase_2_vocabularies_equal_the_schema_enums():
    reg = D["registration"]["properties"]
    tooth = reg["teeth"]["items"]["properties"]
    assert _enum(D["check"]["properties"]["check"]) == list(vocab.REGISTRATION_CHECKS)
    assert _enum(D["check"]["properties"]["state"]) == list(vocab.CHECK_STATES)
    assert _enum(reg["side"]) == list(vocab.SIDE_STATES)
    assert _enum(reg["marks"]["items"]) == list(vocab.REGISTRATION_MARKS)
    assert _enum(reg["identity"]) == list(vocab.IDENTITY_STATES)
    assert _enum(tooth["state"]) == list(vocab.TOOTH_STATES)
    assert _enum(tooth["reasons"]["items"]) == list(vocab.TOOTH_REASONS)
    assert _enum(tooth["marks"]["items"]) == list(vocab.TOOTH_MARKS)
    assert _enum(tooth["level"]) == list(vocab.LEVELS)
    link = D["link"]["properties"]
    assert _enum(link["side"]) == list(vocab.LINK_SIDES)
    assert _enum(link["reasons"]["items"]) == list(vocab.LINK_REASONS)
    assert _enum(link["identity"]) == list(vocab.IDENTITY_STATES)
    assert _enum(link["level"]) == list(vocab.LEVELS)
    frame = D["frame"]["properties"]
    assert _enum(frame["kind"]) == list(vocab.FRAME_KINDS)
    assert _enum(frame["state"]) == list(vocab.FRAME_STATES)
    assert _enum(frame["system"]) == list(vocab.NAMED_SYSTEMS)
    assert _enum(frame["convention"]) == list(vocab.FRAME_CONVENTIONS)
    given = D["module_result"]["properties"]["given"]["oneOf"][1]["items"]["properties"]
    assert _enum(given["role"]) == list(vocab.GIVEN_ROLES)


def test_the_phase_3_vocabularies_equal_the_schema_enums():
    view = D["view"]["properties"]
    assert _enum(view["role"]) == list(vocab.VIEW_ROLES)
    assert _enum(view["problem"]) == list(vocab.VIEW_PROBLEMS)
    decision = D["decision"]["properties"]
    assert _enum(decision["kind"]) == list(vocab.DECISION_KINDS)
    assert _enum(decision["answer"]) == [a for a in vocab.DECISION_ANSWERS if a != "revoked"]   # a withdrawal is
    assert _enum(decision["state"]) == list(vocab.DECISION_STATES)                            # in the journal only
    assert _enum(D["module_result"]["properties"]["quality_check"]) == list(vocab.QUALITY_CHECKS)


def test_the_schema_refuses_unknown_fields_everywhere():
    """PLT-CASE-01: every object of the schema is closed."""
    open_objects = []

    def walk(node, where):
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node and node.get("additionalProperties") is not False:
                open_objects.append(where)
            for k, v in node.items():
                walk(v, f"{where}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{where}/{i}")

    walk(SCHEMA, "#")
    assert open_objects == []
