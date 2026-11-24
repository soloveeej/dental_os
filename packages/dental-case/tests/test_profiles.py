"""Build profiles (PLT-PROF-01; decisions Г-3, Р-3, Р-6): the `product` profile holds no module or model that may
not be in it, and the builder enforces the active profile."""
from __future__ import annotations

import json

import pytest
import yaml

from dentalcase import build, synthetic, vocab

from conftest import PACKAGE, REPO

PROFILES = build.profiles()


def test_the_profiles_file_names_the_two_profiles():
    assert sorted(PROFILES["profiles"]) == sorted(vocab.PROFILES)


def test_personal_research_has_every_module_and_the_face_scan():
    pr = PROFILES["profiles"]["personal_research"]
    workspace_modules = sorted(p.name for p in (REPO / "packages").iterdir()
                               if p.name.startswith("dental-") and p.name != "dental-case" and (p / "pyproject.toml").exists())
    assert sorted(pr["modules"]) == workspace_modules
    assert pr["face_scan"] is True


def test_product_holds_nothing_that_may_not_be_in_it():
    product = PROFILES["profiles"]["product"]
    never, candidates = set(PROFILES["never_in_product"]), set(PROFILES["product_candidates"])
    assert not never & candidates
    assert set(product["modules"]) <= candidates
    assert not set(product["modules"]) & never
    assert product["face_scan"] is False                       # decision Р-6
    registry = {m["id"]: m for m in yaml.safe_load((REPO / "models" / "registry.yaml").read_text())["models"]}
    decisions = (PACKAGE / "docs" / "decisions.md").read_text(encoding="utf-8")
    for entry in product["models"]:
        # a model enters `product` only with the user's recorded decision naming it (brief, section 10)
        assert entry["id"] in registry, entry
        assert registry[entry["id"]]["package"] in product["modules"], entry
        assert f"| {entry['decision']} |" in decisions, entry


def test_product_is_not_assembled_until_the_user_decides():
    product = PROFILES["profiles"]["product"]
    assert product["status"] == "not_assembled" and product["modules"] == [] and product["models"] == []


def test_the_builder_refuses_what_the_profile_lacks(tmp_path):
    m = synthetic.lay_out(tmp_path / "a", ("intraoral_scan", "ceph"))
    doc = build.build(m, tmp_path / "a", profile="product")
    assert {r["module"]: r["rejection"]["code"] for r in doc["module_results"]} == {
        "dental-seg": "module_not_in_profile", "dental-ceph": "module_not_in_profile"}
    assert doc["provenance"]["profile"] == "product"
    assert all(o["assessment"] == "not_assessed" for o in doc["outputs"])
    m = synthetic.lay_out(tmp_path / "b", ("face_scan",))
    with pytest.raises(build.ManifestError, match="face scan"):
        build.build(m, tmp_path / "b", profile="product")


def test_a_module_in_the_profile_is_read_and_one_outside_is_not(tmp_path, monkeypatch):
    patched = json.loads(json.dumps(PROFILES))
    patched["profiles"]["product"]["modules"] = ["dental-seg"]
    monkeypatch.setattr(build, "profiles", lambda: patched)
    m = synthetic.lay_out(tmp_path, ("intraoral_scan", "ceph"))
    doc = build.build(m, tmp_path, profile="product")
    accepted = {r["module"]: r["accepted"] for r in doc["module_results"]}
    assert accepted == {"dental-seg": True, "dental-ceph": False}
