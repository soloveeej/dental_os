"""The import: one file, one declared state; the scale never assumed; quality facts; nothing but geometry kept."""
import hashlib
import json

import numpy as np
import pytest

from dentalface import meshio, scan, synthetic
from test_mesh import grid

OK = dict(state="rest", source="face_scanner", case_id="SYNTHFC1", study_id="face-1")


def raw_patch(**kw):
    return synthetic._obj(*grid(**kw))


def test_an_import_says_what_it_read_and_validates(clean):
    root, made = clean
    for state in synthetic.STATES:
        doc, ply = scan.load(root / state)
        assert not list(scan.validator("face_scan.v1.schema.json").iter_errors(doc))
        assert doc["state"] == state and doc["research_use_only"] is True and doc["synthetic"] is True
        assert doc["surface"]["sha256"] == hashlib.sha256(ply).hexdigest() == made["states"][state]["surface_sha256"]
        raw = (root / made["states"][state]["raw"]).read_bytes()
        assert doc["input"] == {"type": meshio.file_type(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        assert doc["surface"]["units"] == "as_exported"


def test_the_scale_is_unverified_unless_the_calibration_is_declared():
    doc, _ = scan.import_scan(raw_patch(), **OK)
    assert doc["scale"] == {"status": "unverified", "declared_by": None, "unit": None, "factor_to_mm": None}
    assert scan.NOTICES["scale_unverified"][0] in doc["notices"]["uk"]
    doc, _ = scan.import_scan(raw_patch(), **OK, calibration_declared_by="clinician:dr-demo", declared_unit="mm")
    assert doc["scale"] == {"status": "declared_calibration", "declared_by": {"role": "clinician", "id": "dr-demo"},
                            "unit": "mm", "factor_to_mm": 1.0}
    assert scan.NOTICES["scale_declared"][1] in doc["notices"]["en"]


@pytest.mark.parametrize("change,code", [
    # who declares is a closed list - the clinician alone: no other role, and no word that could be a name
    ({"calibration_declared_by": "patient:p-1", "declared_unit": "mm"}, "declared_by_role"),
    ({"calibration_declared_by": "assistant:a-1", "declared_unit": "mm"}, "declared_by_role"),
    ({"calibration_declared_by": "solovei_ivan:clinician", "declared_unit": "mm"}, "declared_by_role"),
    # a calibration without the unit of the file says nothing of the file; a unit nobody answers for is assumed
    ({"calibration_declared_by": "clinician:dr-demo"}, "declaration_incomplete"),
    ({"declared_unit": "mm"}, "declaration_incomplete"),
    ({"calibration_declared_by": "clinician:dr-demo", "declared_unit": "cm"}, "declared_unit"),
    ({"calibration_declared_by": "clinician:dr-demo", "declared_unit": "inch"}, "declared_unit"),
])
def test_who_may_declare_a_calibration_and_what_it_must_name(change, code):
    """The review's R4-02, R4-13."""
    with pytest.raises(scan.ImportRefused) as e:
        scan.import_scan(raw_patch(), **{**OK, **change})
    assert e.value.code == code
    assert scan.DECLARERS == ("clinician",) and scan.DECLARED_UNITS == ("mm",)


def test_the_day_is_whole_days_from_the_anchor_and_never_read_from_the_file():
    doc, _ = scan.import_scan(raw_patch(), **OK)
    assert doc["days_from_anchor"] is None
    doc, _ = scan.import_scan(raw_patch(), **OK, days_from_anchor=-12)
    assert doc["days_from_anchor"] == -12
    for bad in (1.5, "3", True, 36601, -36601):
        with pytest.raises(scan.ImportRefused) as e:
            scan.import_scan(raw_patch(), **OK, days_from_anchor=bad)
        assert e.value.code == "days_from_anchor"


@pytest.mark.parametrize("change,code", [
    ({"state": "unknown"}, "state"), ({"state": None}, "state"), ({"source": "scanner"}, "source"),
    ({"case_id": "ivan"}, "case_id"), ({"case_id": "12345678"}, "case_id"), ({"study_id": "Face 1"}, "study_id"),
    ({"study_id": "face-20261201"}, "study_id"),
    # a date with separators - year first or day first - is no study id either (dental-case would refuse the file)
    ({"study_id": "face-2090-12-01"}, "study_id"), ({"study_id": "face_2090_12_01"}, "study_id"),
    ({"study_id": "face-01-12-2090"}, "study_id"), ({"study_id": "visit-1-12-2090"}, "study_id"),
    # a year with a month, a date with a two-digit year, a bare year, two numbers: none is an id (review R4-17)
    ({"study_id": "face-2090-12"}, "study_id"), ({"study_id": "visit-90-12-01"}, "study_id"),
    ({"study_id": "face-2090"}, "study_id"), ({"study_id": "t-12-1"}, "study_id"),
    ({"study_id": "face-1234"}, "study_id"),
    ({"calibration_declared_by": "clinician:dr-2090-12-01", "declared_unit": "mm"}, "declared_by"),
    ({"calibration_declared_by": "Dr Demo", "declared_unit": "mm"}, "declared_by"),
    ({"calibration_declared_by": "clinician:a12345", "declared_unit": "mm"}, "declared_by"),
    ({"calibration_declared_by": "clinician:dr-12-3", "declared_unit": "mm"}, "declared_by"),
])
def test_what_a_declaration_may_not_be(change, code):
    with pytest.raises(scan.ImportRefused) as e:
        scan.import_scan(raw_patch(), **{**OK, **change})
    assert e.value.code == code


@pytest.mark.parametrize("study_id", ["face", "face2", "face-1", "face-rest", "visit-2-rest", "face-12", "face999"])
def test_an_ordinary_study_id_is_taken(study_id):
    doc, _ = scan.import_scan(raw_patch(), **{**OK, "study_id": study_id})
    assert doc["study_id"] == study_id


def test_a_file_that_is_no_surface_is_refused_with_the_readers_code():
    with pytest.raises(scan.ImportRefused) as e:
        scan.import_scan(b"v 0 0 0\nv 1 0 0\nv inf 1 0\nf 1 2 3\n", **OK)
    assert e.value.code == "not_finite"
    with pytest.raises(scan.ImportRefused) as e:
        scan.import_scan(b"\x00\x01 neither", **OK)
    assert e.value.code == "type_unknown"


def test_nothing_of_the_file_but_its_geometry_reaches_the_outputs(clean):
    root, made = clean
    for state in synthetic.STATES:
        raw = (root / made["states"][state]["raw"]).read_bytes()
        assert synthetic.PLANTED_TEXT.encode() in raw                # the raw export does carry it
        doc, ply = scan.load(root / state)
        text = json.dumps(doc, ensure_ascii=False)
        for word in (synthetic.PLANTED_TEXT, "texture_of_the_scan", "skin", str(root)):
            assert word not in text and word.encode() not in ply
        V, F = meshio.read_own(ply)
        V0, F0, _ = meshio.read(raw)
        assert len(F) == len(F0) and np.allclose(np.sort(V, axis=0), np.sort(V0, axis=0))


def test_the_quality_facts_and_their_advice(tmp_path):
    doc, _ = scan.import_scan(raw_patch(), **OK)
    q = doc["quality"]
    assert q["flags"] == [] and q["advice"] == [] and q["facts"]["parts"] == 1 and q["facts"]["holes"] == 0
    assert [(n["check"], n["reason"]) for n in q["not_assessed"]] == list(scan.NOT_ASSESSED)
    assert scan.NOTICES["not_assessed"][0] in doc["notices"]["uk"]
    doc, _ = scan.import_scan(raw_patch(without={(1, 1), (4, 3)}), **OK)
    assert doc["quality"]["flags"] == ["holes_present"] and doc["quality"]["facts"]["holes"] == 2
    assert "(2)" in doc["quality"]["advice"][0]["uk"] and "(2)" in doc["quality"]["advice"][0]["en"]
    made = synthetic.make(tmp_path, holes=3, seed=5)
    assert scan.load(tmp_path / "rest")[0]["quality"]["facts"]["holes"] == 3 and made["holes"] == 3
    # the retractor scan of the phantom holds the teeth as a part of their own: a fact, said as it is
    q = scan.load(tmp_path / "retractor")[0]["quality"]
    assert "separate_parts" in q["flags"] and q["facts"]["parts"] >= 2


def test_the_same_file_gives_the_same_outputs():
    a, b = scan.import_scan(raw_patch(), **OK), scan.import_scan(raw_patch(), **OK)
    assert a[1] == b[1] and json.dumps(a[0], sort_keys=True) == json.dumps(b[0], sort_keys=True)


def test_a_folder_whose_surface_is_not_the_documents_is_refused(tmp_path):
    doc, ply = scan.import_scan(raw_patch(), **OK)
    scan.write(tmp_path / "a", doc, ply)
    assert scan.load(tmp_path / "a")[0] == doc
    other = scan.import_scan(raw_patch(without={(2, 2)}), **OK)[1]
    (tmp_path / "a" / scan.SURFACE_FILE).write_bytes(other)
    with pytest.raises(scan.ImportRefused) as e:
        scan.load(tmp_path / "a")
    assert e.value.code == "surface_is_not_the_documents"
    with pytest.raises(scan.ImportRefused) as e:
        scan.load(tmp_path / "nothing-here")
    assert e.value.code == "not_an_import_folder"
