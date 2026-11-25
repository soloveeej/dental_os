"""Role x operation (audit 17.11.2026, P1-14): every operation of api/openapi.yaml lists its roles in `x-roles`;
any other role gets 403, an unknown or missing token 401. The table is read from the contract, so a role
widened in the code (F1, F2, F5, P2, P3), a token accepted without being known (P4) or a new operation without
roles is caught here. Also: a result is checked before it is stored (V8), and the uploaded file name is kept
nowhere (F4)."""
import json
import uuid
from pathlib import Path

import pytest
import yaml

from api_helpers import H, K, ROLE_TOKENS, _analyze, _upload_all, client  # noqa: F401
from photoanalysis.testing import encode_jpeg, synthetic_case

ROOT = Path(__file__).resolve().parents[2]
SPEC = yaml.safe_load((ROOT / "api" / "openapi.yaml").read_text(encoding="utf-8"))
METHODS = ("get", "post", "put", "patch", "delete")
OPERATIONS = [(m, path, op) for path, item in SPEC["paths"].items() for m, op in item.items() if m in METHODS]
PATH_VALUES = {"case_id": "KASE0001", "timepoint": "initial", "image_id": "img_x", "analysis_id": str(uuid.uuid4()),
               "overlay_id": "ov_1"}


def test_the_contract_has_19_operations_each_with_its_roles():
    assert len(OPERATIONS) == 19
    for _, path, op in OPERATIONS:
        assert "x-roles" in op, f"{op['operationId']}: no x-roles"
        assert set(op["x-roles"]) <= set(ROLE_TOKENS), op["operationId"]
        assert bool(op["x-roles"]) == (op.get("security") != []), f"{op['operationId']}: roles and security disagree"


def _call(c, method, path, op, token):
    url = path.format(**PATH_VALUES)
    headers = {**({"Authorization": f"Bearer {token}"} if token else {}), **K(), "If-Match": '"1"'}
    if op["operationId"] == "uploadImage":
        _, imgs = synthetic_case()
        return c.post(url, files={"file": ("x.jpg", encode_jpeg(imgs["img_smile"]), "image/jpeg")}, headers=headers)
    kw = {"json": {}} if method in ("post", "patch") else {}
    return c.request(method.upper(), url, headers=headers, **kw)


@pytest.mark.parametrize("method,path,op", OPERATIONS, ids=[op["operationId"] for _, _, op in OPERATIONS])
def test_role_by_operation(client, method, path, op):
    c, _ = client
    allowed = set(op["x-roles"])
    if not allowed:                                   # health checks: no token needed
        assert _call(c, method, path, op, None).status_code == 200
        return
    for role, token in ROLE_TOKENS.items():
        status = _call(c, method, path, op, token).status_code
        if role in allowed:
            assert status not in (401, 403), f"{role} refused ({status})"
        else:
            assert status == 403, f"{role} allowed ({status})"
    assert _call(c, method, path, op, "not-a-known-token").status_code == 401    # P4
    assert _call(c, method, path, op, None).status_code == 401


def test_v8_an_invalid_result_is_never_stored(client, monkeypatch):
    """Even when the pipeline returns no problems, the API checks the result again before it stores it."""
    import photoanalysis.api.app as app_module

    real = app_module.run_case

    def unchecked(*a, **kw):
        res = real(*a, **kw)
        res.result["summary"]["text"] += " extra"
        res.problems = []                              # as if the pipeline had not checked (K1)
        return res

    monkeypatch.setattr(app_module, "run_case", unchecked)
    c, _ = client
    c.post("/v1/cases", json={"case_id": "KASE0001"}, headers=H())
    _upload_all(c)
    aid = _analyze(c)
    env = c.get(f"/v1/analyses/{aid}", headers=H()).json()
    assert env["state"] == "failed" and env["result"] is None and "contract" in env["error"]["title"]


def test_f4_the_uploaded_file_name_is_kept_nowhere(client):
    c, app = client
    c.post("/v1/cases", json={"case_id": "KASE0001"}, headers=H())
    _, imgs = synthetic_case()
    marker = "MARKERNAMEZQX"
    r = c.post("/v1/cases/KASE0001/timepoints/initial/images",
               files={"file": (f"{marker}.jpg", encode_jpeg(imgs["img_smile"]), "image/jpeg")},
               data={"view_hint": "eo_frontal_smile"}, headers=H(**K()))
    assert r.status_code == 201 and marker not in r.text
    iid = r.json()["image_id"]
    aid = _analyze(c)
    store = app.state.store
    assert marker not in json.dumps(store.get_json("image_meta", iid))
    assert marker not in json.dumps(store.get_json("analyses", aid))
    assert all(marker not in json.dumps(e) for e in app.state.audit.entries())


def test_the_api_contract_is_valid_openapi_3_1():
    validator = pytest.importorskip("openapi_spec_validator")
    validator.validate(SPEC, base_uri=(ROOT / "api" / "openapi.yaml").as_uri())


@pytest.mark.parametrize("case_id", ["Ivanenko_P", "0042", "K1", "kase0001", "12345678", "KASE0001_upper"])
def test_a_case_id_that_is_not_a_pseudonym_is_refused(client, case_id):
    """Audit P2-16: only the clinic's pseudonym (8 capitals and digits, at least one letter) - a name, a card number
    or a date never reaches the store or the access log."""
    client = client[0]
    r = client.post("/v1/cases", json={"case_id": case_id}, headers=H("doc"))
    assert r.status_code in (400, 422), (case_id, r.status_code)
    # in a path the contract's body check does not run: the path check alone refuses it, before the store is asked
    if "/" not in case_id:
        r = client.get(f"/v1/cases/{case_id}", headers=H("doc"))
        assert r.status_code == 400 and "case_id" in r.json()["title"], (case_id, r.status_code, r.text)
    assert client.post("/v1/cases", json={"case_id": "KASE0002"}, headers=H("doc")).status_code == 201
