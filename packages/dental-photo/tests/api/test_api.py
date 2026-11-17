import uuid

import pytest
from fastapi.testclient import TestClient

from photoanalysis.api.app import create_app
from photoanalysis.testing import SyntheticTruth, encode_jpeg, synthetic_case, synthetic_image

TOKENS = {"doc": {"user_id": "dr_1", "role": "doctor"}, "asst": {"user_id": "as_1", "role": "assistant"},
          "svc": {"user_id": "planner", "role": "service"}}


def H(token="doc", **extra):
    return {"Authorization": f"Bearer {token}", **extra}


def K():
    return {"Idempotency-Key": str(uuid.uuid4())}


@pytest.fixture()
def client(tmp_path):
    app = create_app(tmp_path, tokens=TOKENS, insecure_dev=True, synchronous=True)
    return TestClient(app), app


def _upload(c, case_id, iid, si, key=None):
    return c.post(f"/v1/cases/{case_id}/timepoints/initial/images",
                  files={"file": (f"{iid}.jpg", encode_jpeg(si), "image/jpeg")}, data={"view_hint": si.state.view_type},
                  headers=H("asst", **(key or K())))


def _upload_all(c, case_id="K1", imgs=None):
    if imgs is None:
        _, imgs = synthetic_case()
    ids = {}
    for iid, si in imgs.items():
        r = _upload(c, case_id, iid, si)
        assert r.status_code == 201, r.text
        ids[iid] = r.json()["image_id"]
    return ids, imgs


def _analyze(c, case_id="K1"):
    r = c.post(f"/v1/cases/{case_id}/timepoints/initial/analyses", json={}, headers=H(**K()))
    assert r.status_code == 202
    return r.json()["analysis_id"]


def _landmark_overrides(image_id, si):
    return [{"target": {"kind": "landmark", "image_id": image_id, "ref": n}, "field": "xy", "new_value": [lm.x, lm.y]}
            for n, lm in si.state.landmarks.items()]


def _review(c, aid, rev, status="in_review", overrides=(), token="doc"):
    return c.post(f"/v1/analyses/{aid}/review", json={"status": status, "overrides": list(overrides)},
                  headers=H(token, **{"If-Match": f'"{rev}"'}))


def test_auth_roles_and_problem_format(client):
    c, _ = client
    assert c.get("/v1/cases/K1").status_code == 401
    assert c.post("/v1/cases", json={"case_id": "K1"}, headers=H("svc")).status_code == 403
    assert c.post("/v1/cases", json={"case_id": "K1"}, headers=H("asst")).status_code == 201
    r = c.post("/v1/cases", json={"case_id": "K1"}, headers=H("asst"))
    assert r.status_code == 409 and r.headers["content-type"].startswith("application/problem+json")


def test_case_holds_no_personal_identifiers(client):
    c, _ = client
    r = c.post("/v1/cases", json={"case_id": "K1", "patient": {"age_years": 30, "name": "Іваненко", "phone": "+380"}}, headers=H())
    assert r.status_code == 422 and "name" in r.json()["detail"]
    assert c.get("/v1/cases/K1", headers=H()).status_code == 404
    assert c.post("/v1/cases", json={"case_id": "bad id"}, headers=H()).status_code == 422


def test_idempotency_is_scoped_and_bound_to_the_request(client):
    c, _ = client
    for cid in ("K1", "K2"):
        c.post("/v1/cases", json={"case_id": cid}, headers=H())
    _, imgs = synthetic_case()
    key = K()
    r1 = _upload(c, "K1", "s", imgs["img_smile"], key)
    assert _upload(c, "K1", "s", imgs["img_smile"], key).json()["image_id"] == r1.json()["image_id"]   # replay
    assert _upload(c, "K1", "a", imgs["img_apart"], key).status_code == 422                            # other payload
    r2 = _upload(c, "K2", "s", imgs["img_smile"], key)                                                 # other case
    assert r2.status_code == 201 and r2.json()["image_id"] != r1.json()["image_id"]
    bad = c.post("/v1/cases/K1/timepoints/initial/images", files={"file": ("x.jpg", encode_jpeg(imgs["img_smile"]), "image/jpeg")},
                 headers=H(**{"Idempotency-Key": "not-a-uuid"}))
    assert bad.status_code == 400
    assert c.post("/v1/cases/K1/timepoints/2026-10-30/images", files={"file": ("x.jpg", b"x", "image/jpeg")},
                  headers=H(**K())).status_code == 400
    r = c.post("/v1/cases/K1/timepoints/initial/images", files={"file": ("x.txt", b"hello", "text/plain")}, headers=H(**K()))
    assert r.status_code == 415 and r.json()["code"] == "UNSUPPORTED_MEDIA"


def test_full_flow_review_and_audit(client):
    c, app = client
    c.post("/v1/cases", json={"case_id": "K1", "patient": {"age_years": 30, "sex": "female"},
                              "complaints_text": "хочу рівну посмішку"}, headers=H())
    ids, imgs = _upload_all(c)
    assert c.get(f"/v1/images/{ids['img_smile']}/content", headers=H("svc")).status_code == 403
    aid = _analyze(c)
    env = c.get(f"/v1/analyses/{aid}", headers=H()).json()
    assert env["state"] == "completed" and env["result"]["revision"] == 1
    assert "хочу" not in str(env["result"])  # complaints never enter results
    smile = ids["img_smile"]
    # after an analysis exists, image corrections go through the review (contract: 409 USE_REVIEW)
    r = c.patch(f"/v1/images/{smile}", json={"parity": "direct", "reason": "confirmed"}, headers=H())
    assert r.status_code == 409 and r.json()["code"] == "USE_REVIEW"
    ovs = [{"target": {"kind": "image_parity", "image_id": smile, "ref": smile}, "field": "parity", "new_value": "direct"}]
    r = _review(c, aid, 1, overrides=ovs + _landmark_overrides(smile, imgs["img_smile"]))
    assert r.status_code == 200 and r.json()["revision"] == 2
    params = {p["key"]: p for p in r.json()["result"]["parameters"] if p["fdi"] is None}
    assert params["smile.occlusal_cant.interpupillary"]["value"] == pytest.approx(2.0, abs=0.3)
    assert _review(c, aid, 1, "approved").status_code == 412
    assert _review(c, aid, 2, "approved", token="asst").status_code == 403
    pi = c.get(f"/v1/analyses/{aid}/planner-inputs", headers=H("svc"))
    assert pi.status_code == 200 and pi.json()["revision"] == 2
    ov = r.json()["result"]["overlays"]
    assert ov and ov[0]["uri"].startswith(f"/v1/analyses/{aid}/overlays/")
    svg = c.get(ov[0]["uri"], headers=H())
    assert svg.headers["content-type"].startswith("image/svg+xml")
    log = app.state.audit
    assert log.verify() == []
    actions = [e["action"] for e in log.entries()]
    assert {"image.upload", "analysis.start", "analysis.review", "planner.read"} <= set(actions)
    assert all("хочу" not in str(e) for e in log.entries())


def test_parity_correction_after_placing_points_keeps_the_sign(client):
    """Points placed on a mirrored selfie before its parity was known must move with the later flip."""
    c, _ = client
    c.post("/v1/cases", json={"case_id": "K1"}, headers=H())
    t = SyntheticTruth()
    selfie = synthetic_image("eo_frontal_smile", "img_smile", truth=t, mirrored=True, seed=1)
    ids, _ = _upload_all(c, imgs={"img_smile": selfie})
    smile = ids["img_smile"]
    aid = _analyze(c)
    # the doctor marks the points on the photo as it is shown (positional names), parity still undetermined
    r = _review(c, aid, 1, overrides=_landmark_overrides(smile, selfie))
    assert r.status_code == 200
    ovs = [{"target": {"kind": "image_parity", "image_id": smile, "ref": smile}, "field": "parity", "new_value": "mirrored"}]
    r = _review(c, aid, 2, overrides=ovs)
    assert r.status_code == 200
    doc = r.json()["result"]
    img = next(i for i in doc["images"] if i["image_id"] == smile)
    assert img["parity"]["value"] == "mirrored" and img["flip_applied"] is True
    cant = next(p for p in doc["parameters"] if p["key"] == "smile.occlusal_cant.interpupillary")
    assert cant["value"] == pytest.approx(t.occlusal_cant_deg, abs=0.3)   # not -2.0


def test_failed_reviews_change_nothing_and_history_is_kept(client):
    c, _ = client
    c.post("/v1/cases", json={"case_id": "K1"}, headers=H())
    ids, imgs = _upload_all(c)
    aid = _analyze(c)
    smile = ids["img_smile"]
    bad_view = [{"target": {"kind": "image_view", "image_id": smile, "ref": smile}, "field": "view_type",
                 "new_value": "eo_frontal_smile_typo"}]
    assert _review(c, aid, 1, "approved_with_changes", bad_view).status_code == 422
    env = c.get(f"/v1/analyses/{aid}", headers=H()).json()
    assert env["revision"] == 1 and env["result"]["doctor_review"]["status"] == "pending"
    p = next(x for x in env["result"]["parameters"] if x["key"] == "face.thirds")
    bad_value = [{"target": {"kind": "parameter", "ref": p["parameter_id"]}, "field": "value", "new_value": "abc"}]
    assert _review(c, aid, 1, "approved_with_changes", bad_value).status_code == 422
    good = [{"target": {"kind": "parameter", "ref": p["parameter_id"]}, "field": "value", "new_value": 0.9}]
    r = _review(c, aid, 1, "approved_with_changes", good)
    assert r.status_code == 200
    # a later review with a re-analysis keeps the earlier override in the record and in the value
    r = _review(c, aid, 2, overrides=_landmark_overrides(smile, imgs["img_smile"]))
    assert r.status_code == 200
    doc = r.json()["result"]
    assert [o["override_id"] for o in doc["doctor_review"]["overrides"]][0] == "ovr_2_1"
    q = next(x for x in doc["parameters"] if x["parameter_id"] == p["parameter_id"])
    assert q["value"] == 0.9 and q["overridden_by"] == "ovr_2_1"


def test_deletion_cascades(client):
    c, app = client
    c.post("/v1/cases", json={"case_id": "K1"}, headers=H())
    _, imgs = synthetic_case()
    key = K()
    rest = _upload(c, "K1", "img_rest", imgs["img_rest"], key).json()["image_id"]
    aid = _analyze(c)
    assert c.delete(f"/v1/images/{rest}", headers=H("asst")).status_code == 403
    assert c.delete(f"/v1/images/{rest}", headers=H()).status_code == 204
    assert c.get(f"/v1/images/{rest}", headers=H()).status_code == 404
    assert c.get(f"/v1/analyses/{aid}", headers=H()).status_code == 404          # results computed with it
    again = _upload(c, "K1", "img_rest", imgs["img_rest"], key)                    # no replay of the deleted image
    assert again.status_code == 201 and again.json()["image_id"] != rest
    assert not [k for k in app.state.store.list("overlays") if k.startswith(aid)]


def test_catalog_and_health(client):
    c, _ = client
    assert c.get("/healthz").json()["status"] == "ok"
    cat = c.get("/v1/catalog/parameters", headers=H()).json()
    assert any(i["key"] == "smile.arc" and i["label_uk"] == "Дуга посмішки" for i in cat["items"])
    profiles = c.get("/v1/catalog/norm-profiles", headers=H()).json()["items"]
    assert all(not e["norm"]["verified"] for p in profiles for e in p["entries"])
