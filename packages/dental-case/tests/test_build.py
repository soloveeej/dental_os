"""Building and storing a case (PLT-CASE-03): inputs are referred to by hash, a new input is a new version that
names the previous one, a stored version is never overwritten; the manifest names files the way the intake does."""
from __future__ import annotations

import hashlib
import json

import pytest

from dentalcase import build, case, synthetic


def _make(tmp_path, modalities=("intraoral_scan", "cbct"), **variant):
    return synthetic.make_case(tmp_path, modalities, **variant)


def test_the_same_input_gives_the_same_version(tmp_path):
    first = _make(tmp_path)
    m = json.loads((tmp_path / "manifest.json").read_text())
    again = build.write(tmp_path, build.build(m, tmp_path))
    assert again["case_version"] == 1 and case.case_sha256(again) == case.case_sha256(first)
    assert not (tmp_path / "versions").exists()


def test_a_changed_input_makes_a_new_version_that_names_the_old_one(tmp_path):
    first = _make(tmp_path)
    m = json.loads((tmp_path / "manifest.json").read_text())
    seg = tmp_path / m["studies"][0]["results"][0]["path"]
    doc = json.loads(seg.read_text())
    doc["meta"]["status"] = "reviewed"                  # the clinician reviewed the labels in dental-seg
    seg.write_text(json.dumps(doc))
    assert build.changed_inputs(tmp_path, first) == [m["studies"][0]["results"][0]["path"]]
    second = build.write(tmp_path, build.build(m, tmp_path))
    assert second["case_version"] == 2
    assert second["previous_version_sha256"] == case.case_sha256(first)
    kept = tmp_path / "versions" / f"{case.case_sha256(first)}.json"
    assert hashlib.sha256(kept.read_bytes()).hexdigest() == case.case_sha256(first)
    assert second["module_results"][0]["review"] == "confirmed"
    assert "/previous_version_sha256" not in second["null_reasons"]
    assert build.changed_inputs(tmp_path, second) == []


def test_a_stored_version_is_never_overwritten(tmp_path):
    first = _make(tmp_path)
    m = json.loads((tmp_path / "manifest.json").read_text())
    kept = tmp_path / "versions" / f"{case.case_sha256(first)}.json"
    kept.parent.mkdir()
    kept.write_text("{}")                               # something else under the old version's name
    m["clinical_input"]["sex"] = "male"
    with pytest.raises(RuntimeError):
        build.write(tmp_path, build.build(m, tmp_path))
    assert kept.read_text() == "{}"


def test_another_case_in_the_folder_is_refused(tmp_path):
    _make(tmp_path)
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["case_id"] = "SYNTHPT2"
    with pytest.raises(case.CaseError):
        build.write(tmp_path, build.build(m, tmp_path))


@pytest.mark.parametrize("path", ["modules/cbct/analysis.json", "modules/cbct/../cbct/dental-ct-1.json",
                                  "modules/scan-upper/dental-ct-1.json", "/abs/modules/cbct/dental-ct-1.json",
                                  "modules/cbct/demo_20900101000000_cbct.json"])
def test_a_module_file_must_carry_the_intakes_name(tmp_path, path):
    synthetic.lay_out(tmp_path, ("cbct",))
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["studies"][0]["results"][0]["path"] = path
    with pytest.raises(build.ManifestError):
        build.build(m, tmp_path)


def test_a_module_must_analyse_its_studys_modality(tmp_path):
    synthetic.lay_out(tmp_path, ("cbct",))
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["studies"][0]["results"][0]["module"] = "dental-seg"
    with pytest.raises(build.ManifestError):
        build.build(m, tmp_path)


def test_an_age_for_a_study_the_case_lacks_is_refused(tmp_path):
    synthetic.lay_out(tmp_path, ("cbct",))
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["clinical_input"]["age_at_study"]["ceph"] = {"value": 30, "unit": "years", "declared_by": "clinician"}
    with pytest.raises(build.ManifestError):
        build.build(m, tmp_path)


def test_a_refused_file_is_kept_with_its_hash_and_reason(tmp_path):
    synthetic.lay_out(tmp_path, ("photo",))
    m = json.loads((tmp_path / "manifest.json").read_text())
    p = tmp_path / m["studies"][0]["results"][0]["path"]
    p.write_bytes(b"not json")
    d = build.build(m, tmp_path)
    r = d["module_results"][0]
    assert (r["accepted"], r["rejection"], r["sha256"]) == (False, {"code": "not_json"},
                                                            hashlib.sha256(b"not json").hexdigest())
    assert d["null_reasons"]["/module_results/0/kind"] == {"reason": "result_not_accepted", "codes": ["not_json"]}
    smile = next(o for o in d["outputs"] if o["output_id"] == "smile_face_frontal")
    assert smile["reason"] == "result_not_accepted"


def test_the_dates_of_mri_and_photos_are_null_with_their_reason(tmp_path):
    d = _make(tmp_path, ("tmj_mri", "photo", "cbct"))
    reasons = {s["modality"]: d["null_reasons"][f"/studies/{i}/days_from_anchor"] for i, s in enumerate(d["studies"])}
    assert reasons["tmj_mri"] == {"reason": "date_not_provided_by_module", "codes": ["tmj_P2-06"]}
    assert reasons["photo"] == {"reason": "date_not_provided_by_module", "codes": ["photo_P2-01"]}
    assert reasons["cbct"]["reason"] == "not_implemented_in_this_version"


def test_every_study_without_a_declared_age_has_a_null_with_its_reason(tmp_path):
    d = _make(tmp_path, ("cbct", "photo"), clinical="stage_only")
    assert d["clinical_input"]["age_at_study"] == {"cbct": None, "photo": None}
    assert d["null_reasons"]["/clinical_input/age_at_study/cbct"] == {"reason": "awaiting_clinician"}


def test_one_writer_at_a_time(tmp_path, monkeypatch):
    import threading
    import time

    from dentalcase import locks

    first = _make(tmp_path)
    monkeypatch.setattr(build, "WRITE_WAIT", 0.3)
    with locks.exclusive(tmp_path / build.LOCK, "a write"):          # another writer holds the case past the wait
        with pytest.raises(FileExistsError):
            build.write(tmp_path, first)
    held = threading.Event()

    def short_writer():
        with locks.exclusive(tmp_path / build.LOCK, "a write"):
            held.set()
            time.sleep(0.1)
    t = threading.Thread(target=short_writer)
    t.start()
    held.wait()
    assert build.write(tmp_path, first)["case_version"] == 1         # waits for a short writer, then writes
    t.join()
    (tmp_path / build.LOCK).write_text("left by a writer that was killed")  # a lock file alone stops nothing
    assert build.write(tmp_path, first)["case_version"] == 1


def test_verify_finds_an_edited_case_document(tmp_path):
    _make(tmp_path)
    assert build.verify(tmp_path) == []
    stored = json.loads((tmp_path / "case.json").read_text())
    stored["module_results"][0]["review"] = "confirmed"          # edited by hand, not by the module
    stored["module_results"][0]["source_review_status"] = "reviewed"
    (tmp_path / "case.json").write_text(json.dumps(stored))
    assert "module_results" in build.verify(tmp_path)


def test_the_product_profile_takes_no_attachment_of_unknown_kind(tmp_path):
    m = synthetic.lay_out(tmp_path, ("photo",), attachments=("other",))
    with pytest.raises(build.ManifestError, match="attachment"):
        build.build(m, tmp_path, profile="product")


def test_verify_names_a_stale_case(tmp_path):
    _make(tmp_path)
    stored = json.loads((tmp_path / "case.json").read_text())
    stored["provenance"]["status_map_sha256"] = "0" * 64
    (tmp_path / "case.json").write_text(json.dumps(stored))
    assert build.verify(tmp_path) == ["stale: status_map.yaml"]
