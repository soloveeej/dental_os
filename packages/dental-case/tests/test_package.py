"""The package skeleton: version, intended use and the approved glossary load and are consistent."""

from importlib import resources

import yaml

import dentalcase


def test_version_and_intended_use():
    assert dentalcase.__version__ == "0.1.0.dev0"
    assert dentalcase.INTENDED_USE.startswith("Research use only")


def test_the_glossary_is_approved_and_every_term_has_both_languages():
    g = yaml.safe_load(resources.files("dentalcase").joinpath("glossary.yaml").read_text(encoding="utf-8"))
    assert g["version"] == "0.1.0" and g["status"] == "approved"
    ids = [t["id"] for t in g["terms"]]
    assert len(ids) == len(set(ids)), "duplicate term ids"
    for t in g["terms"]:
        assert t["uk"].strip() and t["en"].strip() and t["meaning"].strip(), t["id"]
        assert t["src"] in {"approved", "proposed"}, t["id"]
    # an approved glossary holds no proposed term (a new term makes it a draft again)
    assert all(t["src"] == "approved" for t in g["terms"])
