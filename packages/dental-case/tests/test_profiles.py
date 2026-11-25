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
        assert entry["sha256"] == registry[entry["id"]]["sha256"], entry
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
    seg = json.loads((synthetic.FIXTURES / "dental-seg/scan_lower_ortho.json").read_text())
    patched = json.loads(json.dumps(PROFILES))
    patched["profiles"]["product"]["modules"] = ["dental-seg"]
    patched["profiles"]["product"]["models"] = [{"id": "x", "sha256": seg["provenance"]["model"]["sha256"], "decision": "x"}]
    monkeypatch.setattr(build, "profiles", lambda: patched)
    m = synthetic.lay_out(tmp_path, ("intraoral_scan", "ceph"))
    doc = build.build(m, tmp_path, profile="product")
    accepted = {r["module"]: r["accepted"] for r in doc["module_results"]}
    assert accepted == {"dental-seg": True, "dental-ceph": False}


def _patched(monkeypatch, modules, models):
    patched = json.loads(json.dumps(PROFILES))
    patched["profiles"]["product"].update(modules=modules, models=models)
    monkeypatch.setattr(build, "profiles", lambda: patched)


def test_a_result_of_a_model_outside_product_is_refused(tmp_path, monkeypatch):
    """The model a dental-seg document names (provenance.model.sha256) must be one of product's models."""
    seg = json.loads((synthetic.FIXTURES / "dental-seg/scan_lower_ortho.json").read_text())
    _patched(monkeypatch, ["dental-seg"], [])
    m = synthetic.lay_out(tmp_path / "a", ("intraoral_scan",), jaws="lower")
    r = build.build(m, tmp_path / "a", profile="product")["module_results"][0]
    assert (r["accepted"], r["rejection"]["code"]) == (False, "model_not_in_profile")
    _patched(monkeypatch, ["dental-seg"], [{"id": "x", "sha256": seg["provenance"]["model"]["sha256"], "decision": "x"}])
    m = synthetic.lay_out(tmp_path / "b", ("intraoral_scan",), jaws="lower")
    assert build.build(m, tmp_path / "b", profile="product")["module_results"][0]["accepted"] is True


def test_a_photo_result_of_a_trained_model_is_refused_in_product(tmp_path, monkeypatch):
    _patched(monkeypatch, ["dental-photo"], [])
    m = synthetic.lay_out(tmp_path, ("photo",), photo="extraoral_only")
    r = build.build(m, tmp_path, profile="product")["module_results"][0]
    runtimes = {c for c in json.dumps(json.loads((synthetic.FIXTURES / "dental-photo/extraoral_only.json")
                                                 .read_text())["model_versions"]).split('"') if c in ("rules", "onnx")}
    assert r["accepted"] is (runtimes <= {"rules"})


def _with_file(tmp_path, modalities, module_file, edit, **variant):
    m = synthetic.lay_out(tmp_path, modalities, **variant)
    p = tmp_path / m["studies"][0]["results"][0]["path"]
    doc = json.loads((synthetic.FIXTURES / module_file).read_text())
    edit(doc)
    p.unlink()
    p.write_text(json.dumps(doc))
    return m


def test_a_result_whose_model_is_not_recorded_is_refused_in_product(tmp_path, monkeypatch):
    """dental-ct labels made by a model it does not name, or a dental-seg document without its model."""
    _patched(monkeypatch, ["dental-ct", "dental-seg"], [])

    def unnamed(d):
        d["provenance"].update(labels_source="model", model=None)
    m = _with_file(tmp_path / "ct", ("cbct",), "dental-ct/research/analysis.json", unnamed, ct="clinical_mode")
    r = build.build(m, tmp_path / "ct", profile="product")["module_results"][0]
    assert (r["accepted"], r["rejection"]) == (False, {"code": "model_not_in_profile", "codes": ["model=not_recorded"]})
    m = _with_file(tmp_path / "seg", ("intraoral_scan",), "dental-seg/scan_lower_ortho.json",
                   lambda d: d["provenance"].update(model=None), jaws="lower")
    r = build.build(m, tmp_path / "seg", profile="product")["module_results"][0]
    assert r["accepted"] is False and r["rejection"]["code"] in ("model_not_in_profile", "schema_invalid")
