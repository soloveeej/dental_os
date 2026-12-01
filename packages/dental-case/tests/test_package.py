"""The package: version, intended use, the glossary, and every shown value holding a glossary term."""
from __future__ import annotations

from importlib import resources

import yaml

import dentalcase
from dentalcase import capabilities, vocab

from conftest import PACKAGE


def _glossary() -> dict:
    return yaml.safe_load(resources.files("dentalcase").joinpath("glossary.yaml").read_text(encoding="utf-8"))


def test_version_and_intended_use():
    assert dentalcase.__version__ == "0.1.0.dev0"
    assert dentalcase.INTENDED_USE.startswith("Research use only")


def test_the_glossary_is_well_formed_and_its_approved_part_is_whole():
    g = _glossary()
    ids = [t["id"] for t in g["terms"]]
    assert len(ids) == len(set(ids)), "duplicate term ids"
    for t in g["terms"]:
        assert t["uk"].strip() and t["en"].strip() and t["meaning"].strip(), t["id"]
        assert t["src"] in {"approved", "proposed"}, t["id"]
    approved = [t for t in g["terms"] if t["src"] == "approved"]
    if g["status"] == "approved":
        assert len(approved) == len(g["terms"]), "an approved glossary holds no proposed term"
        assert g["approved"]["version"] == g["version"]
    else:
        assert g["status"] == "draft" and len(approved) < len(g["terms"]), "a draft holds proposed terms"
    # 0.1.0 (35 terms), 0.2.0 (95 more) and 0.3.0 (50 more) were approved on 2026-11-25, 0.4.0 (96 more) on
    # 2026-12-01 under the user's standing instruction of 2026-11-30 (docs/decisions.md): none may disappear
    assert len(approved) >= 276


def test_every_value_the_platform_shows_has_a_glossary_term():
    terms = {t["id"] for t in _glossary()["terms"]}
    missing = []
    for name, prefix in vocab.GLOSSARY_PREFIX.items():
        values = getattr(vocab, name)
        missing += [f"{name}: {prefix}{v}" for v in values if f"{prefix}{v}" not in terms]
    missing += [f"output: {row['id']}" for row in capabilities.matrix()["outputs"] if row["id"] not in terms]
    if "attachment" not in terms:
        missing.append("modality: attachment")
    missing += [f"platform code: {c}" for c in capabilities.PLATFORM_CODES
                if "code_" + c.replace(".", "_") not in terms]
    assert missing == []


def test_the_ukrainian_names_of_the_outputs_are_the_approved_matrix_rows():
    """The output words come from the matrix the user approved (step 0b, section 6), unchanged and in order."""
    text = (PACKAGE / "docs" / "phase0" / "step0b.md").read_text(encoding="utf-8")
    section = text.split("## 6. Матриця можливостей", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| ") and not line.startswith(("| Вихід", "| ---"))]
    approved = [r.split("|")[1].strip() for r in rows]
    by_id = {t["id"]: t for t in _glossary()["terms"]}
    ours = [by_id[row["id"]]["uk"] for row in capabilities.matrix()["outputs"]]
    assert ours == approved


def test_the_status_map_shows_only_the_display_vocabulary():
    sm = yaml.safe_load(resources.files("dentalcase").joinpath("status_map.yaml").read_text(encoding="utf-8"))
    assert sm["display"] == list(vocab.REVIEW_DISPLAY)
    for module, spec in sm["modules"].items():
        assert set(spec["map"].values()) <= set(vocab.REVIEW_DISPLAY), module
