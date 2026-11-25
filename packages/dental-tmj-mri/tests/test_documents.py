"""The documents a resuming session reads first name the state of the code, not an older one
(audit of 2026-11-18, P3-03: README said the key images were not built, the stage-1 record named
its decisions only to ADR-0013)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from tmjmri import assemble as A
from tmjmri.report import load_glossary

PKG = Path(__file__).resolve().parents[1]
ROOT = PKG.parents[1]


def _flat(text: str) -> str:
    return " ".join(text.split())


def _adrs() -> list[int]:
    return sorted(int(p.name[:4]) for p in (PKG / "docs" / "adr").glob("[0-9][0-9][0-9][0-9]-*.md"))


def test_the_architecture_names_the_current_contract_versions():
    arch = ROOT / "docs" / "architecture.md"
    if not arch.is_file():
        pytest.skip("not in the monorepo")
    text = _flat(arch.read_text(encoding="utf-8"))
    block = text[text.index("**TMJ MRI**"):]
    block = block[:block.index(" - **")]
    clinical = yaml.safe_load((PKG / "src/tmjmri/schemas/clinical_input.schema.json").read_text(encoding="utf-8"))
    assert f"`tmj_findings.json` (`src/tmjmri/schemas/`, {A.SCHEMA_VERSION})" in block
    assert f"`tmj_flags.json` ({A.FLAGS_SCHEMA_VERSION})" in block
    assert f"`clinical_input.json` ({clinical['properties']['schema_version']['const']})" in block


def test_the_readme_names_the_current_rules_glossary_and_newest_adr():
    readme = _flat((PKG / "README.md").read_text(encoding="utf-8"))
    rules = yaml.safe_load((PKG / "src/tmjmri/rules/tmj_rules.yaml").read_text(encoding="utf-8"))
    assert f"(rules {rules['rules_version']})" in readme
    assert f"(glossary {load_glossary().version})" in readme
    status = readme[readme.index("## Status"):readme.index("## Install")]
    assert f"ADR-{_adrs()[-1]:04d}" in status
    assert "key-slice images and overlays (stage R" not in readme      # built: ADR-0023


def test_the_stage_1_record_names_in_its_header_every_decision_it_records():
    text = (PKG / "docs/gates/stage-1.md").read_text(encoding="utf-8")
    header, body = text.split("## Deliverables", 1)
    named = set(re.findall(r"^## .*?(ADR-\d{4})", body, flags=re.M))
    assert named and named <= set(re.findall(r"ADR-\d{4}", header)), sorted(named - set(re.findall(r"ADR-\d{4}", header)))


def test_the_version_names_the_newest_adr():
    """0.<newest ADR>.<release> (audit of 2026-11-18, P3-09): an ADR added without raising the
    version fails here."""
    import tomllib

    import tmjmri

    project = tomllib.loads((PKG / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == tmjmri.__version__
    major, minor, release = (int(x) for x in tmjmri.__version__.split("."))
    assert (major, minor) == (0, _adrs()[-1]) and release >= 0
    assert f"({tmjmri.__version__}:" in _flat((PKG / "README.md").read_text(encoding="utf-8"))
