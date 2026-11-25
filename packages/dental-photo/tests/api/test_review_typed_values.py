"""The doctor's review (audit 17.11.2026): a typed value, the rejected result, the record of who reviewed.

P0-01: after the doctor typed a value, the approved result named the old number and the opposite side while
block 3 received the new number with `usable: true` and confidence 1.0, and any number (1e9) was accepted.
"""
import pytest

from api_helpers import H, _analyze, _landmark_overrides, _review, _upload_all, client  # noqa: F401
from photoanalysis.contracts import check_references, validate_result
from photoanalysis.report.summary import check_texts

CANT = "smile.occlusal_cant.interpupillary"


def _reviewed_case(c, language=None):
    """The synthetic case after a review that confirmed the parity of the smile and placed its points (revision 2)."""
    c.post("/v1/cases", json={"case_id": "KASE0001"}, headers=H())
    ids, imgs = _upload_all(c)
    aid = _analyze(c, language=language)
    smile = ids["img_smile"]
    ovs = [{"target": {"kind": "image_parity", "image_id": smile, "ref": smile}, "field": "parity", "new_value": "direct"}]
    r = _review(c, aid, 1, overrides=ovs + _landmark_overrides(smile, imgs["img_smile"]))
    assert r.status_code == 200, r.text
    return aid, r.json()["result"]


def _param(doc, key):
    return next(p for p in doc["parameters"] if p["key"] == key and p["fdi"] is None)


def _typed(pid, value, unit):
    return [{"target": {"kind": "parameter", "ref": pid}, "field": "value", "new_value": value,
             **({"unit": unit} if unit is not None else {})}]


def _texts(doc, pid):
    return [s["text"] for s in doc["summary"]["sentences"] if s["parameter_ids"] == [pid]]


@pytest.mark.parametrize("language,side_word", [("uk", "лівий бік пацієнта нижче"), ("en", "patient's left side lower")])
def test_a_typed_value_is_what_the_text_and_block_3_say(client, language, side_word):
    """E25 of the audit: the measured cant is +2.1 (right side lower); the doctor types -2.0 (left side lower)."""
    c, _ = client
    aid, doc = _reviewed_case(c, language)
    cant = _param(doc, CANT)
    assert cant["value"] > 1.0 and cant["value_source"] == "computed"
    r = _review(c, aid, doc["revision"], "approved_with_changes", _typed(cant["parameter_id"], -2.0, "deg"))
    assert r.status_code == 200, r.text
    new = r.json()["result"]
    p = next(x for x in new["parameters"] if x["parameter_id"] == cant["parameter_id"])
    assert p["value"] == -2.0 and p["value_source"] == "doctor_typed" and p["confidence"] is None
    assert p["value_ci95"] is None and p["overridden_by"] == new["doctor_review"]["overrides"][-1]["override_id"]
    for text in _texts(new, p["parameter_id"]) + [p["display_text"]]:
        assert "2.0" in text and side_word in text and "2.1" not in text
    assert _texts(new, p["parameter_id"]), "the approved summary names the typed value"
    assert new["summary"]["text"] == " ".join(s["text"] for s in new["summary"]["sentences"])
    pi = next(x for x in new["planner_inputs"] if x["parameter_id"] == p["parameter_id"])
    assert pi["value"] == -2.0 and pi["confidence"] is None and pi["value_source"] == "doctor_typed"
    assert new["doctor_review"]["overrides"][-1]["unit"] == "deg"
    assert validate_result(new) == [] and check_texts(new, _config()) == []


def _config():
    from photoanalysis.core.config import load_config
    return load_config()


@pytest.mark.parametrize("value,unit,code", [
    (1e9, "deg", "OVERRIDE_OUT_OF_RANGE"),       # E10 of the audit: accepted before
    (-91.0, "deg", "OVERRIDE_OUT_OF_RANGE"),     # beyond the angle between two lines
    (-2.0, None, "OVERRIDE_UNIT_REQUIRED"),      # a number without its unit
    (-2.0, "mm", "OVERRIDE_UNIT_MISMATCH"),      # a number in another unit than the parameter's
])
def test_a_typed_value_needs_its_unit_and_a_plausible_number(client, value, unit, code):
    c, _ = client
    aid, doc = _reviewed_case(c)
    cant = _param(doc, CANT)
    r = _review(c, aid, doc["revision"], "approved_with_changes", _typed(cant["parameter_id"], value, unit))
    assert r.status_code == 422 and r.json()["code"] == code
    env = c.get(f"/v1/analyses/{aid}", headers=H()).json()
    assert env["revision"] == doc["revision"] and _param(env["result"], CANT)["value"] == cant["value"]


def test_a_typed_value_does_not_lift_what_typing_cannot_resolve(client):
    """A typed number resolves only 'the photo could not give it'; calibration, parity, pose and norm stay (P5)."""
    c, _ = client
    aid, doc = _reviewed_case(c)
    blocked = [pi for pi in doc["planner_inputs"]
               if set(pi["blocking_reasons"]) - {"LOW_CONFIDENCE", "LANDMARK_OCCLUDED", "QC_UNUSABLE"}
               and pi["unit"] != "category"]
    assert blocked, "the synthetic case has inputs blocked by parity, calibration or an unverified norm"
    pi = blocked[0]
    p = next(x for x in doc["parameters"] if x["parameter_id"] == pi["parameter_id"])
    lo, hi = _config().typed_range(p["key"], p["unit"])
    r = _review(c, aid, doc["revision"], "approved_with_changes", _typed(p["parameter_id"], (lo + hi) / 4, p["unit"]))
    assert r.status_code == 200, r.text
    after = next(x for x in r.json()["result"]["planner_inputs"] if x["parameter_id"] == pi["parameter_id"])
    kept = set(pi["blocking_reasons"]) - {"LOW_CONFIDENCE", "LANDMARK_OCCLUDED", "QC_UNUSABLE"}
    assert kept <= set(after["blocking_reasons"]) and after["usable"] is False


def test_approved_with_changes_needs_a_change_and_the_record_names_the_reviewer(client):
    c, _ = client
    aid, doc = _reviewed_case(c)
    assert _review(c, aid, doc["revision"], "approved_with_changes", []).status_code == 422      # P6
    cant = _param(doc, CANT)
    r = _review(c, aid, doc["revision"], "approved_with_changes", _typed(cant["parameter_id"], 1.0, "deg"))
    review = r.json()["result"]["doctor_review"]
    assert review["who"] == {"user_id": "dr_1", "role": "doctor"}                               # P7
    assert {o["who"]["user_id"] for o in review["overrides"]} == {"dr_1"}


def test_a_rejected_result_gives_block_3_nothing_usable(client):
    """P2-13: after 'rejected' no planner input stays usable; a later approval lifts only that reason."""
    c, _ = client
    aid, doc = _reviewed_case(c)
    assert any(pi["usable"] for pi in doc["planner_inputs"])
    r = _review(c, aid, doc["revision"], "rejected")
    assert r.status_code == 200
    out = c.get(f"/v1/analyses/{aid}/planner-inputs", headers=H("svc")).json()
    assert out["review_status"] == "rejected" and not any(pi["usable"] for pi in out["planner_inputs"])
    assert all("REVIEW_REJECTED" in pi["blocking_reasons"] for pi in out["planner_inputs"])
    again = _review(c, aid, r.json()["revision"], "approved").json()["result"]
    assert [pi["usable"] for pi in again["planner_inputs"]] == [pi["usable"] for pi in doc["planner_inputs"]]
    assert not any("REVIEW_REJECTED" in pi["blocking_reasons"] for pi in again["planner_inputs"])


def test_planner_inputs_carry_the_contradictions_about_them(client):
    """P2-13: block 3 sees a contradiction that concerns the parameter of one of its inputs."""
    c, app = client
    aid, doc = _reviewed_case(c)
    a = app.state.store.get_json("analyses", aid)
    pid = a["result"]["planner_inputs"][0]["parameter_id"]
    a["result"]["contradictions"] = [{"contradiction_id": "c_001", "code": "MIDLINE_PHOTO_SCAN_MISMATCH",
                                      "severity": "medium", "text": "x", "parameter_ids": [pid], "sources": []},
                                     {"contradiction_id": "c_002", "code": "PHOTO_SCAN_DATE_GAP", "severity": "low",
                                      "text": "y", "parameter_ids": [], "sources": []}]
    app.state.store.put_json("analyses", aid, a)
    out = c.get(f"/v1/analyses/{aid}/planner-inputs", headers=H("svc")).json()
    assert [x["contradiction_id"] for x in out["contradictions"]] == ["c_001"]


def test_a_typed_value_is_not_carried_into_another_unit(client):
    """P3-11: the record keeps the unit; once the parameter is reported in another unit the number is not
    re-applied to it, and the doctor is asked to type it again."""
    c, app = client
    aid, doc = _reviewed_case(c)
    p = next(x for x in doc["parameters"] if x["unit"] == "ratio" and x["key"] == "face.thirds")
    r = _review(c, aid, doc["revision"], "in_review", _typed(p["parameter_id"], 0.5, "ratio"))
    assert r.status_code == 200 and r.json()["result"]["doctor_review"]["overrides"][-1]["unit"] == "ratio"
    a = app.state.store.get_json("analyses", aid)
    a["result"]["doctor_review"]["overrides"][-1]["unit"] = "mm"     # as if typed when the parameter was in mm
    app.state.store.put_json("analyses", aid, a)
    # a correction of an image recomputes the case; the history of typed values is then applied again
    smile = next(i["image_id"] for i in doc["images"] if i["view_type"] == "eo_frontal_smile")
    recompute = [{"target": {"kind": "image_parity", "image_id": smile, "ref": smile}, "field": "parity",
                  "new_value": "direct"}]
    r = _review(c, aid, a["result"]["revision"], "in_review", recompute)
    assert r.status_code == 200, r.text
    new = r.json()["result"]
    q = next(x for x in new["parameters"] if x["parameter_id"] == p["parameter_id"])
    assert q["value"] != 0.5 and q["value_source"] == "computed"
    assert any(x["code"] == "OVERRIDE_UNIT_CHANGED" and x["parameter_id"] == p["parameter_id"]
               for x in new["needs_review"]["reasons"])


# --- the contract holds the texts to the numbers ------------------------------------------------------------
def _typed_doc(client):
    c, _ = client
    aid, doc = _reviewed_case(c)
    cant = _param(doc, CANT)
    return _review(c, aid, doc["revision"], "approved_with_changes", _typed(cant["parameter_id"], -2.0, "deg")).json()["result"]


def test_contract_refuses_a_text_that_kept_the_old_number(client):
    doc = _typed_doc(client)
    p = _param(doc, CANT)
    old = "Нахил оклюзійної площини (cant), оцінка: 2.1° (0.8–3.3), правий бік пацієнта нижче (img_x)."
    for s in doc["summary"]["sentences"]:
        if s["parameter_ids"] == [p["parameter_id"]]:
            s["text"] = old
    doc["summary"]["text"] = " ".join(s["text"] for s in doc["summary"]["sentences"])
    assert any("does not state the typed value" in x for x in check_references(doc))
    assert any("summary sentence does not state the value" in x for x in check_texts(doc, _config()))


def test_contract_refuses_a_text_with_the_wrong_side(client):
    """Same number, opposite side: only the text check with the configuration sees it."""
    doc = _typed_doc(client)
    p = _param(doc, CANT)
    p["display_text"] = p["display_text"].replace("лівий", "правий")
    assert any("display_text does not state the value" in x for x in check_texts(doc, _config()))
    assert any("display_text" in x for x in validate_result(doc, _config()))


def test_contract_typed_value_belongs_to_its_override(client):
    doc = _typed_doc(client)
    p = _param(doc, CANT)
    for pi in doc["planner_inputs"]:
        if pi["parameter_id"] == p["parameter_id"]:
            pi["value"] = -3.0
    p["value"] = -3.0
    assert any("differs from its override" in x for x in check_references(doc))
    p["value"], p["overridden_by"] = -2.0, "ovr_missing"
    assert any("without its override" in x for x in check_references(doc))
    q = next(x for x in doc["parameters"] if x["value_source"] == "computed" and x["status"] == "determined")
    q["overridden_by"] = doc["doctor_review"]["overrides"][-1]["override_id"]
    assert any("not marked as typed" in x for x in check_references(doc))


def test_contract_typed_value_has_no_confidence(client):
    doc = _typed_doc(client)
    p = _param(doc, CANT)
    p["confidence"] = 1.0
    assert validate_result(doc)
    p["confidence"] = None
    pi = next(x for x in doc["planner_inputs"] if x["parameter_id"] == p["parameter_id"])
    pi["confidence"] = 1.0
    assert validate_result(doc)
    pi["confidence"], pi["value_source"] = None, "computed"
    assert validate_result(doc)


# --- who named the view (audit P1-13) -----------------------------------------------------------------------
def test_a_view_named_by_the_assistant_is_recorded_as_such_until_the_doctor_confirms(client):
    """E9 of the audit: four images uploaded by the assistant came out with view_source doctor, confidence 1.0."""
    c, _ = client
    c.post("/v1/cases", json={"case_id": "KASE0001"}, headers=H())
    ids, _ = _upload_all(c)                               # uploaded by the assistant with a view hint
    aid = _analyze(c)
    doc = c.get(f"/v1/analyses/{aid}", headers=H()).json()["result"]
    assert {i["view_source"] for i in doc["images"]} == {"assistant"}
    waiting = {r["image_id"] for r in doc["needs_review"]["reasons"] if r["code"] == "VIEW_BY_ASSISTANT"}
    assert waiting == set(ids.values()) and doc["needs_review"]["required"] is True
    smile = ids["img_smile"]
    confirm = [{"target": {"kind": "image_view", "image_id": smile, "ref": smile}, "field": "view_type",
                "new_value": "eo_frontal_smile"}]
    new = _review(c, aid, 1, overrides=confirm).json()["result"]
    by_id = {i["image_id"]: i for i in new["images"]}
    assert by_id[smile]["view_source"] == "doctor"
    assert {r["image_id"] for r in new["needs_review"]["reasons"] if r["code"] == "VIEW_BY_ASSISTANT"} == waiting - {smile}


def test_a_view_named_by_the_doctor_is_the_doctors(client):
    c, _ = client
    c.post("/v1/cases", json={"case_id": "KASE0001"}, headers=H())
    from photoanalysis.testing import encode_jpeg, synthetic_case
    _, imgs = synthetic_case()
    si = imgs["img_smile"]
    up = c.post("/v1/cases/KASE0001/timepoints/initial/images", files={"file": ("a.jpg", encode_jpeg(si), "image/jpeg")},
                data={"view_hint": si.state.view_type}, headers=H("doc", **{"Idempotency-Key": "00000000-0000-4000-8000-000000000001"}))
    assert up.status_code == 201 and up.json()["view_source"] == "doctor"
    _, imgs2 = synthetic_case()
    up2 = c.post("/v1/cases/KASE0001/timepoints/initial/images", files={"file": ("b.jpg", encode_jpeg(imgs2["img_rest"]), "image/jpeg")},
                 data={"view_hint": "eo_frontal_rest"}, headers=H("asst", **{"Idempotency-Key": "00000000-0000-4000-8000-000000000002"}))
    assert up2.json()["view_source"] == "assistant"
    fixed = c.patch(f"/v1/images/{up2.json()['image_id']}", json={"view_type": "eo_frontal_rest", "reason": "checked"}, headers=H())
    assert fixed.status_code == 200 and fixed.json()["view_source"] == "doctor"
