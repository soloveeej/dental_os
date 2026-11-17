"""Safeguards the independent audit of 2026-11-18 could remove without a failing test (finding
P1-05: its mutations P11, S38, V50, G55; P12 — the coverage of the OCR — is held by the tests of
the OCR decision), and three the first full run of the mutation set of the same day found
(``tests/mutation``: adr12-10, adr12-15, adr13-24). One test per safeguard, on the property it
protects, not on a formula.

SYNTHETIC data only (prompt section 14).
"""

from __future__ import annotations

import hashlib
import json
import re

import pytest

from synthetic_dicom import SeriesSpec, StudySpec, write_study
from test_datasets import _manifest, _nifti_cohort, _write_manifest
from test_decisions_1106 import _edit, _joint_label_dataset, _series_dir
from tmjmri import validation as V
from tmjmri.datasets.importer import import_dataset
from tmjmri.datasets.integrity import DatasetIntegrityError, dataset_reference, verify_model_card
from tmjmri.datasets.keys import salt_for
from tmjmri.ingest import gates as G
from tmjmri.ingest import laterality as L
from tmjmri.ingest.inventory import build_inventory, make_ref


# ------------------------------------------------------------------ P11: the salt of the refs
def test_the_salt_is_a_random_secret_of_its_key_store(tmp_path):
    """Review of 2026-11-01, blocker 2: patient refs must not be recomputable. The salt is drawn
    at random for each key store — two stores give two salts for the same dataset — and is no
    digest of what the manifest publishes; the store that made it gives it back."""
    first, created = salt_for("cohort_x", tmp_path / "store_a")
    second, created_too = salt_for("cohort_x", tmp_path / "store_b")
    assert created and created_too and re.fullmatch(r"[0-9a-f]{32}", first) and re.fullmatch(r"[0-9a-f]{32}", second)
    assert first != second                                             # not a function of the dataset
    assert salt_for("cohort_x", tmp_path / "store_a") == (first, False)   # kept, not drawn again
    other, _ = salt_for("cohort_y", tmp_path / "store_a")
    assert other != first
    public = ["cohort_x", "cohort_x|0", "cohort_x|2026", "cohort_x.salt"]
    derived = {getattr(hashlib, name)(text.encode()).hexdigest()[:32]
               for name in ("sha256", "sha1", "md5", "sha512", "blake2b") for text in public}
    assert first not in derived and second not in derived


def test_the_same_source_under_two_key_stores_gets_different_refs(tmp_path):
    """What the salt protects: with the manifest and the source in hand, but not the key store,
    nobody recomputes the refs of an import."""
    src = tmp_path / "src"
    _nifti_cohort(src)
    data = _manifest("template_nifti_masks", id="two_stores")
    subjects, salts = [], []
    for name in ("store_a", "store_b"):
        res = import_dataset(_write_manifest(tmp_path, data), src, tmp_path / f"out_{name}", key_dir=tmp_path / name)
        subjects.append(set(json.loads((res.out_dir / "splits.json").read_text())["subjects"]))
        salts.append(res.key_file.read_text().strip())
    assert salts[0] != salts[1] and not subjects[0] & subjects[1]
    assert make_ref("pt", "A01", salts[0]) in subjects[0] and make_ref("pt", "A01", salts[1]) in subjects[1]


# ------------------------------------------------------------------ S38: the sign of the absolute side
def test_the_absolute_side_is_the_sign_of_x_in_lps():
    """DICOM patient coordinates are LPS: +x points to the patient's LEFT; within the margin of
    the midline no side is named."""
    m = L.ABSOLUTE_MARGIN_MM
    assert L.absolute_side(m + 0.1) == "L" and L.absolute_side(50.0) == "L"
    assert L.absolute_side(-m - 0.1) == "R" and L.absolute_side(-50.0) == "R"
    assert L.absolute_side(m) is None and L.absolute_side(-m) is None and L.absolute_side(0.0) is None
    assert L.absolute_side(None) is None


@pytest.mark.parametrize("x, side", [(50.0, "L"), (-50.0, "R")])
def test_a_one_joint_study_without_a_side_label_takes_the_side_of_its_position(tmp_path, x, side):
    """One joint, no tag and no side in the descriptions: nothing to compare with, so the side
    is the weak one of the absolute position — the patient's left for +x — and it is marked for
    confirmation."""
    study = StudySpec([SeriesSpec("PD_TSE_SAG_CLOSED", joint_x=x, series_number=1),
                       SeriesSpec("PD_TSE_SAG_OPEN", joint_x=x, series_number=2, acq_time="101600")])
    write_study(study, tmp_path / "in")
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (st,) = doc["studies"]
    assert len(st["series"]) == 2
    for s in st["series"]:
        assert s["side"]["value"] == side and s["side"]["method"] == "geometry_absolute" and not s["side"]["conflict"]
        assert s["side"]["evidence"] == [f"geometry_absolute:{side}"]
        assert "side_from_absolute_position" in s["needs_confirmation"]
    assert [j["side"] for j in st["joints"]] == [side] and not st["laterality"]["blocks_report"]


# ------------------------------------------------------------------ V50: where the safety metric comes from
def _patients(n: int) -> list[tuple[str, str, str]]:
    return [(f"p{i}", "ddwor", "ddwor") for i in range(n)]


def test_the_safety_metric_counts_only_from_the_external_test():
    """Decision 2026-11-05, item 4 (H1, H8): the safety gate of a disc model is measured on the
    external test. A metric of any other split — however good — does not meet it."""
    card = {"outputs": ["disc_position"], "safety": {V.METRIC_KEY: V.ddwor_safety(_patients(59), datasets=["a" * 64])}}
    assert card["safety"][V.METRIC_KEY]["split"] == "external_test" and V.check_model_card(card) == []
    for split in ("test", "val", "train", "external", None):
        other = {**card, "safety": {V.METRIC_KEY: V.ddwor_safety(_patients(59), split=split, datasets=["a" * 64])}}
        assert other["safety"][V.METRIC_KEY]["passed"]                    # the numbers alone would pass
        assert V.check_model_card(other) == ["the safety metric must come from the external test"]


def test_a_model_card_with_the_metric_of_an_internal_split_is_refused(tmp_path):
    res = _joint_label_dataset(tmp_path, 59, "consensus")
    ref = dataset_reference(res.out_dir, ["train", "external_test"])
    card = {"schema_version": "0.3.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [ref],
            "intended_use": "research_use_only", "outputs": ["disc_position"]}
    metric = V.ddwor_safety(_patients(59), datasets=[ref["dataset_sha256"]])
    assert verify_model_card({**card, "safety": {V.METRIC_KEY: metric}}, [res.out_dir])
    with pytest.raises(DatasetIntegrityError):
        verify_model_card({**card, "safety": {V.METRIC_KEY: {**metric, "split": "test"}}}, [res.out_dir])


# ------------------------------------------------------------------ G55: a series without PixelSpacing
def test_a_series_without_a_pixel_size_fails_its_quality_gate_by_name(tmp_path):
    """Decision 2026-11-06, item 1 (H5): a missing PixelSpacing is unknown, never 1.0 — the
    series fails its gate with the reason `pixel_spacing_missing`, and what depends on it is
    not assessable."""
    geom = {"pixel_spacing_mm": None, "slice_thickness_mm": 3.0, "n_slices": 7, "fov_mm": None}
    failed, _ = G.series_gates(geom, {"agreement": "agree"}, {"label": "oblique_sagittal"}, [], "siemens")
    assert failed == ["pixel_spacing_missing"]
    known, _ = G.series_gates({**geom, "pixel_spacing_mm": [0.5, 0.5]}, {"agreement": "agree"},
                              {"label": "oblique_sagittal"}, [], "siemens")
    assert known == []

    study = StudySpec([SeriesSpec("PD_SAG_R_CLOSED", series_number=1),
                       SeriesSpec("PD_SAG_R_OPEN", series_number=2, acq_time="101600")])
    write_study(study, tmp_path / "in")
    _edit(_series_dir(tmp_path / "in", 1), lambda i, ds: delattr(ds, "PixelSpacing"))
    doc, _ = build_inventory(tmp_path / "in", salt="t")
    (st,) = doc["studies"]
    closed, opened = sorted(st["series"], key=lambda s: s["series_number"])
    assert closed["geometry"]["pixel_spacing_mm"] is None
    assert closed["qc"]["gates_failed"] == ["pixel_spacing_missing"] and opened["qc"]["gates_failed"] == []
    (joint,) = st["joints"]
    assert joint["gates"]["disc_closed"]["status"] == "not_assessable"


# ------------------------------------------------------------------ found by the mutation set (step 7)
def test_a_dataset_the_metric_names_must_be_listed_with_its_external_test(tmp_path):
    """adr12-10 (decision 2026-11-05, item 4): the safety metric counts the external test of the
    datasets it names, and each must be listed in the card WITH that split - a card that lists
    the dataset only for training cannot carry its external-test metric."""
    res = _joint_label_dataset(tmp_path, 59, "consensus")
    train_only = dataset_reference(res.out_dir, ["train"])
    card = {"schema_version": "0.3.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [train_only],
            "intended_use": "research_use_only", "outputs": ["disc_position"],
            "safety": {V.METRIC_KEY: V.ddwor_safety(_patients(59), datasets=[train_only["dataset_sha256"]])}}
    with pytest.raises(DatasetIntegrityError, match="not listed in the card with its external_test split"):
        verify_model_card(card, [res.out_dir])
    both = dataset_reference(res.out_dir, ["train", "external_test"])
    assert verify_model_card({**card, "datasets": [both]}, [res.out_dir])


def test_a_model_card_must_say_what_the_model_outputs(tmp_path):
    """adr12-15: the safety gate applies to a model with disc outputs; a card silent about its
    outputs would pass the gate by saying nothing, so ``outputs`` is required."""
    res = _joint_label_dataset(tmp_path, 59, "consensus")
    ref = dataset_reference(res.out_dir, ["train", "external_test"])
    card = {"schema_version": "0.3.0", "model": {"name": "disc_position", "version": "0.0.1"},
            "code": {"git_sha": "b" * 40, "git_dirty": False}, "datasets": [ref],
            "intended_use": "research_use_only"}                 # no outputs, no safety metric
    with pytest.raises(DatasetIntegrityError, match="schema"):
        verify_model_card(card, [res.out_dir])


def test_a_patient_missed_on_both_joints_counts_once():
    """adr13-24 (decision 2026-11-06, item 4): the safety metric is counted per patient - a
    patient whose two DDwoR joints are both cleared, even as different categories, is one
    miss, not two."""
    base = [(f"p{i}", "ddwor", "ddwor") for i in range(98)]
    for missed in ([("x", "ddwor", "normal"), ("x", "ddwor", "normal")],      # both joints, same output
                   [("x", "ddwor", "normal"), ("x", "ddwor", "ddwr")]):       # both joints, two outputs
        m = V.ddwor_safety(base + missed, datasets=["a" * 64])
        assert (m["n_patients"], m["n_missed"]) == (99, 1)
        assert sum(m["missed_as"].values()) == 2                  # joints by output; the patient counted once
        assert m["passed"] == V.passes(1, 99) is True
