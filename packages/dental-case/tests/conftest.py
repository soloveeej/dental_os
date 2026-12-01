"""Shared helpers of the dental-case tests. Every module output used here is a fixture made by the module itself
(scripts/make_module_fixtures.py; tests/data/modules/fixtures.json says how)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from dentalcase import build, case, synthetic
from phantom_cases import fov, fused, germ, scans  # noqa: F401 - the phase 2 phantom cases, made once per session
from phantom_faces import face_case, heads  # noqa: F401 - the phase 4 phantom faces, made once per session

DATA = Path(__file__).parent / "data"
MODULE_FIXTURES = DATA / "modules"
PACKAGE = Path(__file__).resolve().parents[1]
REPO = PACKAGE.parents[1]


def fixtures_index() -> list[dict]:
    return json.loads((MODULE_FIXTURES / "fixtures.json").read_text(encoding="utf-8"))["files"]


@pytest.fixture(scope="session")
def full_case(tmp_path_factory) -> dict:
    """The case with every modality and the default variant, built once (read-only: tests copy it)."""
    return synthetic.make_case(tmp_path_factory.mktemp("full"), synthetic.vocab.MODALITIES)


@pytest.fixture
def doc(full_case) -> dict:
    return copy.deepcopy(full_case)


def problems_of(d: dict) -> list[str]:
    return case.problems(d)


def rebuild_outputs(d: dict) -> dict:
    """Recompute the contradictions, the derived parts of the registration and the outputs of an edited document, in
    the builder's order."""
    from dentalcase import capabilities, params, registration

    validation_of = {(v["module"], v["module_version"]): v["state"] for v in d["validation"]}
    d["contradictions"] = capabilities.contradictions(d)
    registration.apply(d, params.load())
    d["outputs"] = capabilities.assess(d, validation_of)
    return d


__all__ = ["DATA", "MODULE_FIXTURES", "PACKAGE", "REPO", "build", "fixtures_index", "problems_of",
           "rebuild_outputs"]
