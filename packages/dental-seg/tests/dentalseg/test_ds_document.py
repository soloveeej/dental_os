"""dental-seg 2.0 documents: builder, v1 export and import (OUT-01..05, OUT-54, CONV-07, D-03, D-06)."""

import json
import re

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.collect import collect_labels
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.preprocess import review_skip_reason
from alignerseg.synth import generate_jaw
from dentalseg import document as dm
from dentalseg.validate import validate

DATE = re.compile(r"(19|20)\d\d-\d\d-\d\d|(?<!\d)20\d{6}(?!\d)")


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def _jaw(jaw="lower", seed=0):
    V, F, cls, _ = generate_jaw(jaw, np.random.default_rng(seed), spacing=0.8)
    return V, F, class_to_fdi(cls, jaw)


@pytest.fixture(scope="module")
def lower():
    V, F, fdi = _jaw("lower", 0)
    return V, F, fdi, estimate_frame(V, F)


def test_prediction_document_is_valid_and_complete(lower):
    V, F, fdi, frame = lower
    doc = dm.build(scan_id="AAAAAAAA_lower", jaw="lower", V=V, F=F, labels=fdi, frame=frame,
                   tooth_confidence={41: 0.97})
    assert validate(doc)[0] == []
    codes = sorted(int(c) for c in np.unique(fdi) if c)
    assert [t["code"] for t in doc["teeth"]] == codes
    assert [t["instance_id"] for t in doc["teeth"]] == list(range(1, len(codes) + 1))
    inst = np.asarray(doc["instances"])
    for t in doc["teeth"]:
        assert np.all(inst[fdi == t["code"]] == t["instance_id"])
    assert len(doc["face_labels"]) == len(F) and doc["id_patient"] == "AAAAAAAA"
    t41 = next(t for t in doc["teeth"] if t["code"] == 41)
    assert t41["confidence"]["value"] == 0.97 and t41["mesial_direction"] == "-x"   # quadrant 4: +x is distal
    T, Tinv = np.asarray(doc["frames"]["to_canonical"]), np.asarray(doc["frames"]["from_canonical"])
    assert np.allclose(T @ Tinv, np.eye(4), atol=1e-9) and np.isclose(np.linalg.det(T[:3, :3]), 1.0)
    assert doc["scene"]["edentulous"] is None and doc["edentulous"]["state"] is None
    assert doc["mesh"]["units_detected"] == "mm" and not doc["mesh"]["rescaled"]


def test_special_codes_objects_regions_and_v1_down_mapping(lower):
    V, F, fdi, frame = lower
    labels = fdi.copy()
    gum = np.flatnonzero(labels == 0)
    labels[gum[:200]] = 100                             # base region on part of the gingiva
    labels[gum[200:260]] = 99                           # an object
    labels[gum[260:300]] = 255                          # unknown
    tooth = np.flatnonzero(labels == 31)
    labels[tooth[: len(tooth) // 3]] = 231              # a supernumerary next to 31
    doc = dm.build(scan_id="AAAAAAAA_lower", jaw="lower", V=V, F=F, labels=labels, frame=frame, tags=["denture"])
    assert validate(doc)[0] == []
    sup = next(t for t in doc["teeth"] if t["code"] == 231)
    assert sup["supernumerary"] and sup["fdi"] is None and sup["nearest_fdi"] == 31
    assert doc["objects"][0]["type"] == "removable_prosthesis"
    assert np.all(np.asarray(doc["object_instances"])[labels == 99] == 1)
    assert [r["code"] for r in doc["regions"]] == [100]
    v1 = dm.to_v1(doc)
    lv1 = np.asarray(v1["labels"])
    assert np.all(lv1[labels == 100] == 0) and np.all(lv1[labels == 255] == 99) and np.all(lv1[labels == 231] == 99)
    assert np.all(lv1[labels == 99] == 99) and np.all(lv1[labels == 31] == 31)
    assert np.all(np.asarray(v1["instances"])[lv1 == 99] == 0)        # labeler-style: no instance for 99
    assert set(np.unique(lv1)) <= set(np.unique(fdi)) | {99}


def test_v1_round_trip_of_a_labeler_file(lower, tmp_path):
    """A labeler 1.1-style JSON (no face_labels, saved_at, annotation meta) -> 2.0 -> v1 keeps the labels."""
    V, F, fdi, frame = lower
    v1_in = {"id_patient": "AAAAAAAA", "jaw": "lower", "labels": fdi.tolist(),
             "instances": [0] * len(fdi), "tags": ["implant"],
             "meta": {"status": "labeled", "labeler": "TA", "active_seconds": 600, "edited_vertices": 1234,
                      "version": "1.1", "saved_at": "2099-01-15T10:00:00Z", "source_file": "AAAAAAAA_lower.ply"}}
    doc = dm.from_v1(v1_in, V, F, scan_id="AAAAAAAA_lower", frame=frame)
    assert validate(doc)[0] == []
    assert doc["meta"]["status"] == "labeled" and doc["tags"] == ["implant"]
    assert doc["meta"]["annotation"]["edited_vertices"] == 1234 and doc["meta"]["annotation"]["labeler"] == "TA"
    strings = list(_strings(doc))
    assert "saved_at" not in strings and "source_file" not in strings
    assert not any(DATE.search(s) for s in strings)
    v1_out = dm.to_v1(doc)
    assert v1_out["labels"] == v1_in["labels"] and v1_out["jaw"] == "lower" and v1_out["tags"] == ["implant"]
    assert v1_out["meta"]["status"] == "labeled" and v1_out["meta"]["edited_vertices"] == 1234
    assert "saved_at" not in v1_out["meta"]
    # instances follow the labeler: rank of the code among the teeth present
    codes = sorted(set(v1_in["labels"]) - {0})
    assert np.array_equal(np.asarray(v1_out["instances"]),
                          np.asarray([codes.index(c) + 1 if c else 0 for c in v1_in["labels"]]))
    # face labels derived on read (D-03) and written in both versions
    assert len(doc["face_labels"]) == len(F) and len(v1_out["face_labels"]) == len(F)


def test_deferred_tag_gets_a_reason(lower):
    V, F, fdi, frame = lower
    doc = dm.from_v1({"jaw": "lower", "labels": fdi.tolist(), "tags": ["deferred"], "meta": {"status": "labeled"}},
                     V, F, scan_id="AAAAAAAA_lower", frame=frame)
    assert doc["meta"]["deferred_reason"] == "primary_or_supernumerary" and "deferred" in doc["tags"]


def test_wrong_inputs_raise(lower):
    V, F, fdi, frame = lower
    with pytest.raises(ValueError):
        dm.build(scan_id="AAAAAAAA_lower", jaw="lower", V=V, F=F, labels=np.where(fdi == 41, 19, fdi), frame=frame)
    with pytest.raises(ValueError):
        dm.from_v1({"jaw": "lower", "labels": fdi[:-1].tolist()}, V, F, scan_id="AAAAAAAA_lower", frame=frame)
    with pytest.raises(ValueError):
        dm.from_v1({"jaw": "lower", "labels": fdi.tolist(), "meta": {"status": "done"}}, V, F,
                   scan_id="AAAAAAAA_lower", frame=frame)


def test_flag_mapping_is_closed_and_keeps_unknown_text():
    flags = ["low confidence on tooth 43 (0.78)", "numbering uncertain (margin 0.3): check",
             "numbering: teeth out of arch order: 3/4", "label split across separate regions (possible duplicate)",
             "orientation: unusual arch width 25.0 mm (units? partial scan?)",
             "orientation: arch is far from symmetric (mirror distance 3.1 mm)",
             "orientation: frame was left-handed and x was flipped (bug guard)", "only 9 teeth found",
             "something new"]
    out = dm.map_v1_flags(flags, {43: 5})
    assert [f["code"] for f in out] == ["low_tooth_confidence", "numbering_uncertain", "arch_order_violation",
                                        "split_label", "unusual_arch_size", "arch_asymmetric",
                                        "chirality_conflict", "few_teeth", "unmapped_v1_flag"]
    assert out[0]["target"] == {"tooth": 5} and out[-1]["reason"] == "something new"
    assert dm.map_v1_flags(["low confidence on tooth 21 (0.5)"], {})[0]["target"] == "scan"


def test_written_v1_is_accepted_by_collect_and_preprocess(lower, tmp_path):
    """OUT-54: the v1 export of a reviewed 2.0 document passes the current collect and review gate unchanged."""
    V, F, fdi, frame = lower
    anon = tmp_path / "anon_share"
    save_ply(anon / "AAAAAAAA_lower.ply", V, F)
    doc = dm.build(scan_id="AAAAAAAA_lower", jaw="lower", V=V, F=F, labels=fdi, frame=frame, status="reviewed",
                   annotation={"labeler": "DR", "active_seconds": 300.0, "edited_vertices": 40, "tool_version": "1.2",
                               "null_reasons": {}})
    paths = dm.write(doc, tmp_path / "docs")
    returned = tmp_path / "returned"
    returned.mkdir()
    (returned / "AAAAAAAA_lower.json").write_text(paths["v1"].read_text())
    rows = collect_labels(returned, anon, tmp_path / "clinic_labeled", log=lambda *a: None)
    assert rows[0]["error"] == "" and rows[0]["status"] == "reviewed"
    collected = tmp_path / "clinic_labeled" / "AAAAAAAA" / "AAAAAAAA_lower.json"
    assert review_skip_reason(collected) == ""
    auto = dm.write(dm.build(scan_id="AAAAAAAA_lower", jaw="lower", V=V, F=F, labels=fdi, frame=frame),
                    tmp_path / "auto")
    assert "auto" in review_skip_reason(auto["v1"])
    assert validate(json.loads(paths["v2"].read_text()))[0] == []
