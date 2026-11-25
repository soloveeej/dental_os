"""The photo's day comes with the upload (audit P2-01: days from the patient's anchor, never from the photo's own
date), and the API's access log keeps a keyed head that `photoanalysis audit-verify` checks (audit P2-16)."""
import json

from api_helpers import H, K, client  # noqa: F401
from photoanalysis.cli import main
from photoanalysis.testing import encode_jpeg, synthetic_case


def test_the_photos_day_comes_with_the_upload(client):
    c, _ = client
    assert c.post("/v1/cases", json={"case_id": "KASE0003"}, headers=H("doc")).status_code == 201
    _, imgs = synthetic_case()
    for day, expected in (("12", 12), (None, None)):
        data = {"view_hint": "eo_frontal_smile", **({"days_from_anchor": day} if day is not None else {})}
        r = c.post("/v1/cases/KASE0003/timepoints/initial/images",
                   files={"file": ("x.jpg", encode_jpeg(imgs["img_smile"]), "image/jpeg")}, data=data,
                   headers=H("asst", **K()))
        assert r.status_code == 201 and r.json()["days_from_anchor"] == expected
        assert "days_from_first_scan" not in r.json()


def test_the_access_log_and_its_head(client, tmp_path, monkeypatch, capsys):
    c, _ = client
    c.post("/v1/cases", json={"case_id": "KASE0004"}, headers=H("doc"))
    c.get("/v1/cases/KASE0004", headers=H("doc"))
    monkeypatch.setenv("PHOTOANALYSIS_DEV_INSECURE", "1")
    assert main(["audit-verify", "--data", str(tmp_path)]) == 0
    head = json.loads(capsys.readouterr().out)
    assert head["count"] >= 2 and head["problems"] == []
    assert main(["audit-verify", "--data", str(tmp_path), "--expect", f"{head['count']}:{head['hash']}"]) == 0
    capsys.readouterr()
    log = tmp_path / "audit" / "audit.jsonl"
    lines = log.read_text(encoding="utf-8").splitlines()
    log.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")                  # the last record cut off
    assert main(["audit-verify", "--data", str(tmp_path)]) == 1
    assert "cut off" in capsys.readouterr().out
