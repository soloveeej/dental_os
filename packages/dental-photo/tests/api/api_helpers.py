"""Shared helpers of the API tests: tokens, headers, uploads of the synthetic case, analysis and review calls."""
import uuid

import pytest
from fastapi.testclient import TestClient

from photoanalysis.api.app import create_app
from photoanalysis.testing import encode_jpeg, synthetic_case

TOKENS = {"doc": {"user_id": "dr_1", "role": "doctor"}, "asst": {"user_id": "as_1", "role": "assistant"},
          "svc": {"user_id": "planner", "role": "service"}, "adm": {"user_id": "ad_1", "role": "admin"},
          "aud": {"user_id": "au_1", "role": "auditor"}}
ROLE_TOKENS = {"doctor": "doc", "assistant": "asst", "service": "svc", "admin": "adm", "auditor": "aud"}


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


def _upload_all(c, case_id="KASE0001", imgs=None):
    if imgs is None:
        _, imgs = synthetic_case()
    ids = {}
    for iid, si in imgs.items():
        r = _upload(c, case_id, iid, si)
        assert r.status_code == 201, r.text
        ids[iid] = r.json()["image_id"]
    return ids, imgs


def _analyze(c, case_id="KASE0001", language=None):
    body = {"language": language} if language else {}
    r = c.post(f"/v1/cases/{case_id}/timepoints/initial/analyses", json=body, headers=H(**K()))
    assert r.status_code == 202
    return r.json()["analysis_id"]


def _landmark_overrides(image_id, si):
    return [{"target": {"kind": "landmark", "image_id": image_id, "ref": n}, "field": "xy", "new_value": [lm.x, lm.y]}
            for n, lm in si.state.landmarks.items()]


def _review(c, aid, rev, status="in_review", overrides=(), token="doc"):
    return c.post(f"/v1/analyses/{aid}/review", json={"status": status, "overrides": list(overrides)},
                  headers=H(token, **{"If-Match": f'"{rev}"'}))
