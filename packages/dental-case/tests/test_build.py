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


def _earlier(doc: dict, schema: str, version: str) -> dict:
    """A stored version as an earlier schema wrote it: without the fields that came after it."""
    old = json.loads(json.dumps(doc))
    old.update(schema=schema, schema_version=version)
    if schema not in ("dental-case/0.8", "dental-case/0.9", "dental-case/0.10", "dental-case/0.11", "dental-case/0.12",
                      "dental-case/0.13"):
        old.pop("findings", None)                       # 0.8.0 (Д-141)
    if schema not in ("dental-case/0.7", "dental-case/0.8", "dental-case/0.9", "dental-case/0.10", "dental-case/0.11",
                      "dental-case/0.12", "dental-case/0.13"):
        old.pop("face_registrations", None)             # 0.7.0 (Д-95)
    for r in old["module_results"]:
        if schema in ("dental-case/0.4", "dental-case/0.5"):
            r.pop("quality_check", None)                # 0.6.0 (Д-64)
        if schema == "dental-case/0.4":
            r.pop("module_notices", None)               # 0.5.0 (Д-48)
    if schema == "dental-case/0.4":
        old.pop("views", None)
        old.pop("review", None)
    return old


@pytest.mark.parametrize("schema, version", [("dental-case/0.4", "0.4.0"), ("dental-case/0.5", "0.5.0"),
                                             ("dental-case/0.6", "0.6.0"), ("dental-case/0.7", "0.7.0"),
                                             ("dental-case/0.8", "0.8.0"), ("dental-case/0.9", "0.9.0"),
                                             ("dental-case/0.10", "0.10.0"), ("dental-case/0.11", "0.11.0"),
                                             ("dental-case/0.12", "0.12.0"), ("dental-case/0.13", "0.13.0")])
def test_a_stored_version_of_an_earlier_schema_is_kept_as_it_is_and_named(tmp_path, schema, version):
    """Д-59, Д-64: a case made with an earlier code is made again with this one; its last version stays, unread but
    for its case and version number, under versions/, and the new version names it."""
    first = _make(tmp_path)
    old = _earlier(first, schema, version)
    (tmp_path / "case.json").write_bytes(case.canonical_bytes(old))
    m = json.loads((tmp_path / "manifest.json").read_text())
    second = build.write(tmp_path, build.build(m, tmp_path))
    digest = case.case_sha256(old)
    assert second["case_version"] == old["case_version"] + 1 and second["previous_version_sha256"] == digest
    assert second["schema"] == "dental-case/0.14" and second["schema_version"] == "0.14.0"
    kept = tmp_path / "versions" / f"{digest}.json"
    assert hashlib.sha256(kept.read_bytes()).hexdigest() == digest and json.loads(kept.read_text()) == old
    assert case.load(tmp_path / "case.json")["case_version"] == second["case_version"]


def test_a_stored_version_this_code_cannot_read_is_refused_never_overwritten(tmp_path):
    first = _make(tmp_path)
    m = json.loads((tmp_path / "manifest.json").read_text())
    unknown = dict(first, schema="dental-case/0.3")                        # an older schema than the kept ones
    broken = _earlier(first, "dental-case/0.14", "0.14.0")                 # this schema, a field missing
    nameless = dict(_earlier(first, "dental-case/0.5", "0.5.0"), case_version=None)
    for bad in (unknown, broken, nameless):
        (tmp_path / "case.json").write_bytes(case.canonical_bytes(bad))
        with pytest.raises(case.CaseError):
            build.write(tmp_path, build.build(m, tmp_path))
        assert json.loads((tmp_path / "case.json").read_text()) == bad
        assert not (tmp_path / "versions").exists()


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


def test_a_studys_day_is_the_clinicians_declaration_and_undeclared_it_waits(tmp_path):
    """П-17: every study's day from the anchor is the clinician's declaration - MRI included, whose module writes
    none (ЗК-09); undeclared, the study has no date and waits for the clinician."""
    d = _make(tmp_path / "a", ("tmj_mri", "photo", "cbct"))          # an adult: every study declared at day 0
    assert {s["modality"]: s["days_from_anchor"] for s in d["studies"]} == {"tmj_mri": 0, "photo": 0, "cbct": 0}
    assert not [k for k in d["null_reasons"] if k.endswith("/days_from_anchor")]
    u = _make(tmp_path / "b", ("tmj_mri", "photo", "cbct"), clinical="stage_only")
    for i, s in enumerate(u["studies"]):
        assert s["days_from_anchor"] is None
        assert u["null_reasons"][f"/studies/{i}/days_from_anchor"] == {"reason": "awaiting_clinician"}
        assert u["null_reasons"][f"/clinical_input/days_from_anchor/{s['study_key']}"] == {
            "reason": "awaiting_clinician"}


def test_the_photo_modules_own_day_is_kept_and_compared_with_the_declaration(tmp_path):
    """dental-photo 1.2.0 counts the visit's and each photo's day from the anchor: kept as the module's own dates; a
    declaration of another day is a date contradiction, which withholds the study's date and nothing of its results."""
    d = _make(tmp_path, ("photo",))
    r = d["module_results"][0]
    assert r["module_dates"][0] == {"where": "timepoint", "days_from_anchor": 0}
    assert {x["days_from_anchor"] for x in r["module_dates"]} == {0} and len(r["module_dates"]) > 1
    assert not [c for c in d["contradictions"] if c["topic"] == "date"]
    m = json.loads((tmp_path / "manifest.json").read_text())
    m["clinical_input"]["days_from_anchor"]["photo"]["value"] = 30
    d2 = build.build(m, tmp_path)
    [c] = [c for c in d2["contradictions"] if c["topic"] == "date"]
    assert (c["withholds"], c["sources"]) == ("date", ["clinical_input", r["result_id"]])
    assert c["codes"][:2] == ["clinical_input.days_from_anchor=30", "module_dates.timepoint=0"]
    assert d2["outputs"] == d["outputs"]                    # nothing of the result waits for it


def test_the_photo_modules_own_days_that_differ_are_a_contradiction_of_their_own(tmp_path):
    m = synthetic.lay_out(tmp_path, ("photo",), clinical="stage_only")     # no day declared
    p = tmp_path / m["studies"][0]["results"][0]["path"]
    doc = json.loads(p.read_text())
    doc["images"][0]["days_from_anchor"] = 7
    p.write_text(json.dumps(doc))
    d = build.build(m, tmp_path)
    [c] = [c for c in d["contradictions"] if c["topic"] == "date"]
    assert (c["sources"], c["withholds"]) == ([d["module_results"][0]["result_id"]], "date")
    assert "module_dates.image:1=7" in c["codes"]


def test_the_mandible_state_is_the_declaration_and_unknown_without_one(tmp_path):
    """П-18: the position of the mandible is a property of the study, declared by the clinician."""
    d = _make(tmp_path / "a", ("intraoral_scan",))       # both jaws in the bite, an adult
    assert {s["study_key"]: s["mandible_state"] for s in d["studies"]} == {
        "scan-upper": "habitual_occlusion", "scan-lower": "habitual_occlusion"}
    n = _make(tmp_path / "b", ("intraoral_scan",), bite=False)
    assert {s["mandible_state"] for s in n["studies"]} == {"unknown"}
    assert n["clinical_input"]["mandible_state"] == {"scan-upper": None, "scan-lower": None}


def test_a_studys_day_or_mandible_state_other_than_declared_is_refused(tmp_path):
    d = _make(tmp_path, ("intraoral_scan", "cbct"))
    edited = json.loads(json.dumps(d))
    edited["studies"][0]["days_from_anchor"] = 5
    edited["studies"][1]["mandible_state"] = "open_mouth"
    found = case.problems(edited)
    assert any("day from the anchor is not the declared one" in f for f in found)
    assert any("mandible state is not the declared one" in f for f in found)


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
